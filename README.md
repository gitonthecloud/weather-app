# Weather App

[![deploy](https://github.com/gitonthecloud/weather-app/actions/workflows/deploy.yaml/badge.svg)](https://github.com/gitonthecloud/weather-app/actions/workflows/deploy.yaml)

An AWS event-driven data pipeline written in Python with infrastructure defined as code using AWS SAM. It pulls current weather of four Australian cities from the free [Open-Meteo](https://open-meteo.com/) API, stores the raw responses in S3, processes them and store the results into DynamoDB. Ingestion failures are reported as alarms via email. Processing failures are retried,
and isolated in a dead-letter queue if still unsuccessful, and notified via email.

The project demonstrates:
- Python, library packaging and dependency management (released as a versioned wheel)
- Production-style patterns on AWS: decoupled ingestion and processing, API integration, idempotent writes, partial batch failure handling, least-privilege IAM, infrastructure as code (AWS SAM), automated tests, CI/CD without long-lived credentials (OpenID Connect), and operational alerting.
- Data streaming to PostgreSQL, SQL analytics

## Live demo

Dashboard: https://6ey9p3nyoa.execute-api.ap-southeast-2.amazonaws.com/

![Dashboard](assets/Live-demo.jpg)

Shows the latest reading for each city and a temperature history chart, refreshed from DynamoDB (new data every 15 minutes).


## Architecture

```mermaid
flowchart TD
    EB["EventBridge schedule (every 15 min)"] --> ING["Lambda: ingest"]
    ING -->|HTTPS| OAPI["Open-Meteo API"]
    ING -->|raw JSON| S3[("S3 raw bucket")]
    S3 -->|ObjectCreated notification| Q["SQS queue"]
    Q -->|batches of up to 10| PROC["Lambda: process"]
    PROC --> DDB[("DynamoDB readings table")]
    DDB --> DSTRM["DynamoDB Stream"]
    Q -->|after 3 failed receives| DLQ["Dead-letter queue"]
    DLQ --> ALARM["CloudWatch alarms"]
    ING -.->|invocation errors| ALARM
    ALARM --> SNS["SNS email alert"]
    subgraph optional["Optional PostgreSQL mirror"]
      SY["Lambda: sync"]
      R[("RDS PostgreSQL")]
      SY -.-> R
    end
    DSTRM --> SY
    subgraph lib["packages/weatherlib"]
      W["weatherlib v0.1.0"]
    end
    W -.->|bundled at build time| PROC
    W -.->|bundled at build time| SY
    USER["Browser"] --> HTTP["API Gateway HTTP API (throttled)"]
    HTTP --> API["Lambda: api (read-only)"]
    API --> DDB
```

| Stage       | AWS service | Role                                                                                                                                     |
|-------------|---|------------------------------------------------------------------------------------------------------------------------------------------|
| Schedule    | EventBridge | Triggers ingestion every X minutes, adjustable via GitHub's repository variable, SCHEDULE_EXPRESSION. Default value is `rate(30 minutes)`. |
| Ingest      | Lambda (Python 3.10, arm64) | Fetches current weather per city and writes the raw API response to S3                                                                   |
| Raw storage | S3 | Partitioned as `raw/dt=YYYY-MM-DD/city-timestamp.json`, encrypted, public access blocked, 30-day lifecycle expiry                        |
| Buffer      | SQS + dead-letter queue | Receives S3 event notifications, retries failures, isolates bad messages after 3 attempts                                                |
| Process     | Lambda (Python 3.10, arm64) | Validates and transforms each raw file, writes one item per API response                                                                 |
| Data Store  | DynamoDB (on-demand) | Partition key `city`, sort key `observed_at`                                                                                             |
| Alerting    | CloudWatch alarms + SNS | Sends email on any ingest Lambda error or dead-lettered message                                                                          |
| Analytics | RDS PostgreSQL | **OPTIONAL** SQL analytics with PostgreSQL |
| Public API | API Gateway (HTTP API) | Serves the dashboard and JSON endpoints, rate-limited |
| Query | Lambda (Python 3.10, arm64) | Only reads weather data from DynamoDB |

## Requirements-driven, AI-assisted development

The requirements were written as a task list (docs/requirements-task-list.txt) and given to Claude as the input for generating the code and tests. All generated output have been reviewed, validated with manual deployment and tested with pytest and moto. Deployment is automated with GitHub Actions on every push to main.

Claude proposed the design decisions shown below and I have reviewed them prior to implementation and validated the actual behaviour with manual tests.

## Design decisions

- **SQS between S3 and Lambda**

  SQS provides buffering effect by absorbing big influx of received data, preventing the processor from being overwhelmed. It also facilitates automatic retries, meaning one bad file does not block the rest. After a set number of failures (three), the bad message is moved to a dead-letter queue instead of being retried forever.
  
- **Partial batch failures**

  The processor reports only the failed message IDs (`ReportBatchItemFailures`), so one bad file in a batch of ten does not cause the other nine to be reprocessed.

  
- **Idempotent writes**

  The DynamoDB key is city plus observation time, so reprocessing the same file overwrites the same item rather than creating duplicates. This makes the outcome of redelivered messages idempotent.
  
- **Failure notifications**

  If ingestion fails for any one city, the other cities' data are still written. Each failure reaches the error alarm instead of being silently handled.

- **Raw data is kept**

  Storing the raw API response in S3 means the data can be used later for other purposes without re-fetching e.g. replay, debugging, re-processing / re-transformation.
  
- **Access Control**

  Access privilege is granted to Lambda according to its purpose. Each Lambda receives only the permissions it needs through SAM policy templates (ingestion can write to the bucket; processor can read the bucket and write to the table).

  
- **Infrastructure as code**

  One SAM template defines all resources, so the stack can be created, updated and deleted repeatably.
  
- **No long-lived cloud credentials in CI**

  GitHub Actions authenticates to AWS with OpenID Connect and assumes a role scoped to this repository's `main` branch.

- **Read-only public access**

  The API function can only read the table (DynamoDBReadPolicy), never write.

- **Throttling and alarming**

  The HTTP API is publicly accessible but is rate-limited, so that the aggressive web crawlers or abusers cannot incur a large bill. CloudWatch alarm is set up to monitor and sends email for unusually high traffic volume.

- **Input validation**

  The city parameter is checked against a fixed list, so nothing user-supplied reaches DynamoDB as a key.

- **Same-origin dashboard**

  Thedashboard page and the API share one domain, so no CORS configuration is needed.


## Python Package: weatherlib

A shared library containing weather data model and utility functions is packaged as a versioned wheel and uploaded to S3. The Lambda functions download the wheel at build time and install it in their deployment package.

See [`packages/weatherlib/README.md`](packages/weatherlib/README.md) for details.

## API

| Route       | Returns                          |
|-------------|----------------------------------|
| GET /       | HTML dashboard                   |
| GET /api/latest | Newest reading for each city |
| GET /api/history?city=<city_name> | Last 96 readings (about 24 hours) for specified city |

Unknown cities return 400. Responses are cached for 60 seconds.

```bash
curl -s https://6ey9p3nyoa.execute-api.ap-southeast-2.amazonaws.com/api/latest

{"readings": [{"temperature_c": 16.0, "humidity_pct": 68.0, "city": "Melbourne", "wind_kmh": 21.2, "observed_at": "2026-12-24T07:30"}, {"humidity_pct": 80.0, "city": "Sydney", "temperature_c": 16.4, "wind_kmh": 28.2, "observed_at": "2026-12-24T07:30"}, {"city": "Brisbane", "temperature_c": 26.8, "humidity_pct": 68.0, "wind_kmh": 11.2, "observed_at": "2026-12-24T07:30"}, {"humidity_pct": 19.0, "temperature_c": 34.9, "city": "Perth", "wind_kmh": 12.5, "observed_at": "2026-12-24T07:30"}]}
```

## Tech stack

- **Language:** Python 3.10 (standard library plus `boto3`, which is included in the Lambda runtime)
- **Infrastructure as code:** AWS SAM / CloudFormation
- **AWS services:** EventBridge, Lambda, S3, SQS, DynamoDB, CloudWatch, SNS, IAM, API Gateway (HTTP API)
- **Optional AWS services:** Amazon RDS for PostgreSQL, DynamoDB Streams
- **Dashboard:** single-page HTML with vanilla JavaScript and a Chart.js rendered graph
- **Python Package:** Pytest, ruff, hatchling, GitHub CI and Release 
- **Testing:** pytest, moto (AWS mocking)
- **CI/CD:** GitHub Actions with OIDC

## Repository structure

```
├── docs
│   └── requirements-task-list.txt    # Requirements as a task list
├── LICENSE.txt
├── chart.LICENSE.txt                # LICENSE of Chart.js library
├── package.json                     # for unit testing of dashboard
├── package-lock.json
├── packages                         # Optional PostgreSQL Mirror feature
│   └── weatherlib                   # Shared library for weather data model and utilities
│       ├── LICENSE.txt
│       ├── pyproject.toml
│       ├── README.md
│       │── src
│       │   └─ weatherlib            # package builds from this directory
│       │      ├── __init__.py       # enables package import, with __version__ attribute
│       │      └── py.typed          # tells type checker tools that this package is typed
│       │── tests
│       └── verify.sh                # verifies that the package can be built and installed
├── postgres                         # Optional PostgreSQL Mirror feature
│   ├── analytics
│   │   ├── data                     # Results of analytics queries
│   │   └── queries.sql              # Queries for analytics
│   ├── src
│   │   ├── backfill                 # Backfill from DynamoDB to PostgreSQL
│   │   ├── init                     # Initialize PostgreSQL
│   │   ├── query                    # Query runner
│   │   ├── sync                     # Sync live from DynamoDB to PostgreSQL
│   └── template.yaml                # SAM template for PostgreSQL
├── pytest.ini        
├── README.md
├── requirements-dev.txt
├── src
│   ├── api
│   │   ├── api.py                    # API end point
│   │   ├── dashboard.html            # Dashboard page
│   │   └── static
│   │       ├── app.js                # Javascript for the dashboard
│   │       ├── axes.js               # axes functions
│   │       ├── chart.umd.js          # Chart.js library
│   │       └── style.css             # CSS for the dashboard
│   ├── ingest
│   │   └── ingest.py                 # Fetches weather data and writes raw JSON to S3
│   ├── process
│   │   └── process.py                # Transforms raw files and writes to DynamoDB
├── tests
│   ├── bad.json
|   ├── conftest.py                   # Pytest default set-up
|   ├── helper.py                     # Pytest helper functions
|   ├── js
|   |   ├── axes.test.js
|   |   └── dashboard.test.js
|   ├── test_api.py
|   ├── test_dashboard.py
|   ├── test_ingest.py
│   ├── test_pipeline.py
|   └── test_process.py
├── template.yaml                     # SAM template for the main stack
└── .github/workflows
            ├── deploy.yaml              # Test on every push or PR, deploy on main
            ├── weatherlib-ci.yaml       # CI for weatherlib package
            └── weatherlib-release.yaml  # Release for weatherlib package
```

## Getting started

### Prerequisites

- An AWS account and credentials configured for the AWS CLI
- [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html)
- [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html)
- Python 3.10

### Running the tests

The tests run offline using moto, so no AWS account is needed.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -v
```

### Deploy

PREREQUISITE (If deploying the Optional PostgreSQL Mirror):

1. The main template enables a DynamoDB stream on `ReadingsTable` and exports its ARN (`<stack-name>-ReadingsStreamArn`). This has no effect on the main pipeline itself but it must be defined so that the optional PostgreSQL stack can import it when it is deployed.
2. The main stack must be deployed (instructions shown here) BEFORE the postgreSQL stack (refer to ![PostgreSQL -> Deploy](postgres/README.md))

```bash
sam validate --lint
sam build
sam deploy --guided
```

When prompted, use a lowercase stack name (for example `weather-app`) and the `ap-southeast-2` region, and supply an email address for the `AlertEmail` parameter. Confirm the SNS subscription email that AWS sends, or alarm notifications will not be delivered.

### Verification via manual invocation

Trigger ingestion immediately rather than waiting for the schedule:

```bash
1. sam remote invoke IngestFunction --stack-name weather-app
```

Then, inspect each stage:

```bash
2. aws cloudformation describe-stacks --stack-name weather-app --query 'Stacks[0].Outputs'

3. aws s3 ls s3://BUCKET/raw/ --recursive
(BUCKET is a placeholder. Replace it with RawBucketName’s value from stack outputs above)
```
The S3 bucket overview looks like this:
![S3 overview](assets/S3-overview.jpg)
The S3 bucket contents looks like this:
![S3 contents](assets/S3-contents.jpg)

```bash
4. aws dynamodb query --table-name TABLE \
  --key-condition-expression 'city = :c' \
  --expression-attribute-values '{":c":{"S":"Melbourne"}}'
(TABLE is a placeholder. Replace it with ReadingsTableName’s value from stack outputs above)

5. sam logs --stack-name weather-pipeline --name ProcessFunction --tail

6. You should see four raw files, then four rows in the DynamoDB table.
```
The DynamoDB table looks like this:
![DynamoDB ReadingsTable](assets/DynamoDB-ReadingsTable.jpg)


## Failure handling and operations

| Failure | What happens |
|---|---|
| Weather API call fails for one city | The error is logged, the other cities are still written, and the ingest Lambda fails at the end, triggering the ingest error alarm |
| Raw file is malformed or missing fields | The processor reports that message as failed; SQS retries it up to 3 times, then moves it to the dead-letter queue, which triggers the dead-letter alarm |
| Duplicate delivery from SQS | Harmless, because writes are idempotent |
| Other messages in the same batch | Unaffected, because only the failed message IDs are returned for retry |

To see this in action, upload a malformed file and watch the processor logs, the retries, the dead-letter queue and the alarm email:

```bash
echo '{"city": "broken"}' > bad.json
aws s3 cp bad.json s3://BUCKET/raw/dt=2026-12-02/bad.json
aws sqs receive-message --queue-url DEAD_LETTER_QUEUE_URL
```
(BUCKET is a placeholder. Replace it with RawBucketName’s value from stack outputs above)

The email alert looks like this:
![Email alert](assets/Email-alert.jpg)

To replay a fixed message, correct or re-upload the source object in S3, or redrive the dead-letter queue back to the main queue from the SQS console (Start DLQ redrive).

## CI/CD with GitHub Actions

The CI/CD workflow is implemented using GitHub Actions, it is defined in `.github/workflows/deploy.yml`:

**On every push and pull request to `main`:**

1. installs dependencies and runs the test suite.

2. After tests have passed, assumes an AWS role through OIDC

3. Runs `sam build`

4. Runs `sam deploy`.

Required repository secrets: `AWS_DEPLOY_ROLE_ARN` and `ALERT_EMAIL`. The role used for this sandbox project is set to broad permissions (AdministratorAccess) for simplicity. This is acceptable as the role's trust policy restricts it to this repository's `main` branch. In production, these would be scoped down to the specific resources and actions the stack needs such as
* AWSCloudFormationFullAccess
* IAMFullAccess
* AWSLambda_FullAccess
* AmazonS3FullAccess
* AmazonAPIGatewayAdministrator
* AmazonEC2ContainerRegistryFullAccess

## Cost

Ingestion of four cities's weather data occurs every 15 minutes. At this volume, the billable charges are typically cents per month. If a free tier account is used, it is expected be negligible.

The optional RDS PostgreSQL instance costs roughly USD 18 a month while running. Deploy it to explore the data and delete the stack afterwards.

Unusually high invocations of the public API end point may run up a large bill. A throttle has been set up to keep this in check.

A billing alert is recommended for tracking expenses. This can be set up in `Billing and Cost Management -> Budgets -> Create budget` and once created, go to the `Edit Budget -> Edit Alerts` to add alert to be triggered on condition such as `80% of budgeted amount`.

What doesn't charge
- The DynamoDB stream: an enabled stream with no consumer, or with a paused one, costs nothing. Lambda's reads from a stream aren't billed.
- The Lambdas, the failure queue and the security groups: they cost nothing when idle. The init, backfill and query functions only bill when invoked.
- Networking: the design has no NAT gateway or VPC endpoint, so there's no hourly charge there.

## Clean up

The bucket must be emptied before the stack can be deleted. Other resources do not need explicit deletion and should disappear when the main stack is deleted.

```bash
aws s3 rm s3://BUCKET --recursive
sam delete --stack-name weather-pipeline
```
(BUCKET is a placeholder. Replace it with RawBucketName’s value from stack outputs above)

NOTE: If the optional PostgreSQL stack was deployed, delete it first before deleting the main stack.
The optional PostgreSQL runs on a different stack. Therefore, it needs different instructions.
Refer to (refer to ![PostgreSQL -> Switch it off](postgres/README.md))

## Troubleshooting
The following are some ways to troubleshoot the pipeline:

### How to search for errors in AWS

1. Go to CloudWatch -> Log Analytics

2. Under Query scope, select "Log group", enter the name of the log group whose logs were generated
   by the lambda function that processes the queue
   e.g. /aws/lambda/weather-app-ProcessFunction-xxxxxxxxxxx

3. In the query editor area (blank text field), enter the following:
```
fields @timestamp, @message, @logStream
| filter @message like /ERROR|Exception|KeyError/
| sort @timestamp desc
| limit 100
```
4. Click Run

5. In the result list, click on the message to view its details

### How to inspect message in Dead Letter Queue
```
aws sqs receive-message --queue-url <dead_letter_queue_url>
```
<dead_letter_queue_url> is a placeholder. Replace it with the DeadLetterQueueUrl’s value from stack outputs above.

### How to monitor live logs:
```
sam logs --stack-name STACK_NAME --name ProcessFunction --tail
```
STACK_NAME is a placeholder. Replace it with the stack name used in the `sam deploy` command above.

### Running a CI/CD pipeline in GitHub Actions
When running a GitHub Actions workflow, if the following error is encountered:
```
Error: Could not assume role with OIDC: Not authorized to perform sts:AssumeRoleWithWebIdentity
```
A possible cause is:
Incompatible format of "sub" claim between GitHub Actions's and AWS's

GitHub recently changed the format of the "sub" claim in the OIDC token, which is used
for authentication with AWS. This change has caused issues with assuming roles in AWS
using GitHub Actions.

The mismatch is:
GitHub's claim format: repo:gitonthecloud@<actor_id>/weather-app@<repository_id>:ref:refs/heads/main
AWS's claim format: repo:gitonthecloud/weather-app:ref:refs/heads/main

Fix:
Ensure that the AWS's IAM role used for OIDC has the following in its trust policy:
```bash
"Condition": {
    "StringLike": {
        "token.actions.githubusercontent.com:sub": "repo:gitonthecloud@*/weather-app@*:ref:refs/heads/main"
    }
}
```

## Future enhancements

- Add **Athena** over the partitioned raw data in S3 for ad hoc SQL.
- Add **AWS Lambda Powertools** for structured logging, metrics and tracing.
- At much higher volume, consider the following re-factors: replace the direct S3 trigger with **Kinesis or MSK (Kafka)** and batch writes to the store; setting DynamoDB to on-demand / capacity mode; and setting a Lambda concurrency limit to prevent overwhelming downstream components.
- Add **DynamoDB TTL** if long-term retention in the table is not needed.
- Re-implement the infrastructure in **Terraform** for comparison.
- Narrow the CI deploy role's permissions to privileges on needs basis.

## Data source

Weather data is provided by [Open-Meteo](https://open-meteo.com/) under their terms of use.

## Licence

© 2026 Swee Hing Lee (All rights reserved)

This repository is publicly viewable for portfolio and evaluation purposes only; it is not open source.
