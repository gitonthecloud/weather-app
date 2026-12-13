# Optional PostgreSQL mirror

This is an optional extension of the main stack that adds PostgreSQL feature to the project. Weather data stored in DynamoDB are ideal for fast lookups but may be awkward for ad-hoc analysis. For the purpose of data exploration with SQL (aggregations, window functions, joins),  **Amazon RDS for PostgreSQL** will be used instead. Every DynamoDB record will be transformed and stored in PostgreSQL in real time.

The postgres stack is fully separate from the main pipeline. The main stack only exposes its DynamoDB stream; if the postgres stack is paused or deleted, ingestion and processing on the main stack carry on unaffected.

## How it works

```mermaid
flowchart LR
  subgraph main["Main stack (unchanged)"]
    P[ProcessFunction] --> D[(DynamoDB ReadingsTable)]
  end
  D -- "DynamoDB Stream (NEW_IMAGE)" --> S[SyncFunction]
  subgraph pg["This stack (optional)"]
    S -- "IAM-authenticated, TLS" --> R[(RDS PostgreSQL)]
    S -. "failed batches" .-> Q[SyncFailureQueue]
    I[InitSchemaFunction] -. "one-off" .-> R
    B[BackfillFunction] -. "one-off: scan + invoke" .-> S
  end
  D -. "scan" .-> B
```

1. The main stack enables a stream on `ReadingsTable` and exports its ARN.
2. `SyncFunction` consumes the stream in batches (INSERT and MODIFY events only) and upserts each reading into `weather_observation`, keyed on `(city, observed_at)`.
3. Batches that keep failing are bisected and retried. Bad records are eventually sent to `SyncFailureQueue` so the stream is not blocked. Re-delivered records are harmless because the write is idempotent.
4. `InitSchemaFunction` is run once by hand to create the database user and the schema.
5. `BackfillFunction` is run once by hand to copy historical DynamoDB records that predates the stream. It scans DynamoDB and passes each page to `SyncFunction` as a synthetic stream event, so the same idempotent upsert is reused. It runs outside the VPC and talks to `SyncFunction` through the Lambda API, which avoids a NAT gateway or VPC endpoint.

## Design decisions

| Decision | Why |
|---|---|
| Separate CloudFormation stack | Can be removed or redeployed without touching the main pipeline |
| Stream consumer instead of a second write in `ProcessFunction` | No change to the existing write path; PostgreSQL problems does not affect ingestion |
| IAM database authentication | No database password in Lambda configuration, and no Secrets Manager or NAT gateway cost |
| Private database, security group allows only the Lambdas | Not reachable from the internet |
| Idempotent upsert on `(city, observed_at)` | Safe under retries and duplicate stream deliveries |
| `SyncEnabled` parameter | Pause syncing without deleting anything |
| `DeletionPolicy: Delete` | No orphaned snapshot after teardown => no bill; DynamoDB remains the source of truth |

## Schema

```sql
CREATE TABLE weather_observation (
  city          TEXT        NOT NULL,
  observed_at   TIMESTAMPTZ NOT NULL,   -- UTC, as supplied by the ingest function
  temperature_c NUMERIC(5,2),
  humidity_pct  NUMERIC(5,2),
  wind_kmh      NUMERIC(6,2),
  PRIMARY KEY (city, observed_at)
);
CREATE INDEX idx_obs_time ON weather_observation (observed_at DESC);
```

Timestamps are stored in UTC. The queries convert to `Australia/Melbourne` when they group by day.


## Deploy

1. Prerequisites:
* the main stack deployed with the stream enabled and the`ReadingsStreamArn` export
* a VPC with at least two subnets in different Availability Zones,
* access to the AWS SAM CLI.

```bash
cd postgres
sam build --use-container      # builds the arm64 psycopg wheels
sam deploy --guided            # parameters: MainStackName, VpcId, SubnetIds, MasterPassword, ReadingsTableName
```

```
An example of parameter values to use in the deploy:
    Stack Name [weather-app-pg]: 
	AWS Region [ap-southeast-2]: 
	Parameter Environment [-test]: 
	Parameter MainStackName [weather-app]: 
	Parameter VpcId [vpc-xxxxx]: 
	Parameter SubnetIds [subnet-xxxxx,subnet-xxxxx]: 
	Parameter MasterPassword: 
	Parameter ReadingsTableName [weather-app-ReadingsTable-xxxxx]: 
	Parameter SyncEnabled [true]: 
	Parameter DbName [weather_test]: 
	Parameter AppDbUser [app_test]: 
	Parameter MasterUser [dbadmin_test]: 
	Parameter PostgresVersion [17]: 
	#Shows you resources changes to be deployed and require a 'Y' to initiate deploy
	Confirm changes before deploy [Y/n]: Y
	#SAM needs permission to be able to create roles to connect to the resources in your template
	Allow SAM CLI IAM role creation [Y/n]: Y
	#Preserves the state of previously provisioned resources when an operation fails
	Disable rollback [y/N]: N
	Save arguments to configuration file [Y/n]: Y
	SAM configuration file [samconfig.toml]: 
	SAM configuration environment [default]:
```

2. Create the schema once. The database is private, so this runs as a Lambda inside the VPC, and the admin password is passed in the invocation payload rather than stored in configuration:

```bash
aws lambda invoke \
  --function-name <InitSchemaFunctionName from the stack outputs> \
  --payload '{"master_password":"<password>"}' \
  --cli-binary-format raw-in-base64-out out.json
```

```
If all went well, out.json should contain {"status": "ok"}.

2.1 Inspect the database

Inspect the database to confirm that it is created successfully. Since the
database is private, there is no console query editor for it. The `QueryFunction` is created for this purpose. It runs a single read-only SQL statement inside the VPC and returns the rows (READ ONLY transaction, 10 second timeout, at most 200 rows).
```
```bash
Some useful commands are:
- SELECT tablename FROM pg_tables WHERE schemaname = 'public'
- SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'weather_observation' ORDER BY ordinal_position
- SELECT indexname FROM pg_indexes WHERE tablename = 'weather_observation'
- SELECT count(*) FROM weather_observation
```

```
Two ways to run these commands:

1. Invoke it from the Lambda console (Test tab, event JSON `{"sql": "put command string here"}`)

2. From CLI:
```
```bash
echo '{"sql": "put command string here"}' > q.json

aws lambda invoke --function-name <QueryFunctionName from the stack outputs> \
  --payload fileb://q.json out.json && cat out.json
```

3. If stream is enabled (```SyncEnabled == true```),  new readings will flow into PostgreSQL automatically. Earlier historical data can be replicated once with the backfill:

```bash
aws lambda invoke \
  --function-name <BackfillFunctionName from the stack outputs> \
  --payload '{}' --cli-binary-format raw-in-base64-out backfill-out.json
cat out.json   # {"done": true, "rows_copied": N}
```
```
If `done` is `false`, the run has hit the Lambda time limit: invoke again with `--payload '{"start_key": <start_key from backfill-out.json>}'`. The backfill is idempotent, so re-running it is harmless.
```

## Analysis

Once the deployment succeeded, we can explore the data using SQL. [`analytics/queries.sql`](analytics/queries.sql) contains the following queries:

- Query 1: daily min, max and average temperature per city
- Query 2: a 7-day rolling average using a window function
- Query 3: the three hottest days per city using `RANK()`
- Query 4: the latest reading per city using `DISTINCT ON`

### Analysis Output

Here are the results of a run against readings collected from 3 to 10 December 2026 (every 15 minutes, 96 readings per city per day). The first and last days of the range are partial. Days are Melbourne time.

**Query 1: Daily temperature summary** (one day shown)

| city | day | min_temp_c | max_temp_c | avg_temp_c | readings |
|---|---|---:|---:|---:|---:|
| Brisbane | 2026-12-09 | 17.50 | 29.80 | 24.1 | 96 |
| Melbourne | 2026-12-09 | 10.50 | 20.20 | 15.0 | 96 |
| Perth | 2026-12-09 | 22.80 | 35.90 | 26.9 | 96 |
| Sydney | 2026-12-09 | 15.20 | 24.70 | 20.6 | 96 |

**Query 2: 7-day rolling average** (Melbourne shown; the window is shorter at the start of the range, and 10 December is a partial day)

| day | avg_temp_c | rolling_7d_avg_c |
|---|---:|---:|
| 2026-12-03 | 18.9 | 18.9 |
| 2026-12-04 | 18.7 | 18.8 |
| 2026-12-05 | 18.3 | 18.6 |
| 2026-12-06 | 22.4 | 19.6 |
| 2026-12-07 | 14.5 | 18.6 |
| 2026-12-08 | 13.9 | 17.8 |
| 2026-12-09 | 15.0 | 17.4 |
| 2026-12-10 | 13.9 | 16.7 |

**Query 3: Three hottest days per city**

| city | day | max_temp_c | hot_rank |
|---|---|---:|---:|
| Brisbane | 2026-12-07 | 31.90 | 1 |
| Brisbane | 2026-12-05 | 31.40 | 2 |
| Brisbane | 2026-12-06 | 30.30 | 3 |
| Melbourne | 2026-12-06 | 32.80 | 1 |
| Melbourne | 2026-12-04 | 24.30 | 2 |
| Melbourne | 2026-12-05 | 22.80 | 3 |
| Perth | 2026-12-07 | 39.40 | 1 |
| Perth | 2026-12-08 | 38.80 | 2 |
| Perth | 2026-12-09 | 35.90 | 3 |
| Sydney | 2026-12-04 | 39.70 | 1 |
| Sydney | 2026-12-07 | 31.20 | 2 |
| Sydney | 2026-12-03 | 31.10 | 3 |

**Query 4: Latest reading per city** (timestamps are UTC)

| city | observed_at | temperature_c | humidity_pct | wind_kmh |
|---|---|---:|---:|---:|
| Brisbane | 2026-12-09 14:00 | 21.90 | 99.00 | 6.30 |
| Melbourne | 2026-12-09 14:00 | 13.80 | 64.00 | 10.30 |
| Perth | 2026-12-09 14:00 | 23.40 | 80.00 | 10.10 |
| Sydney | 2026-12-09 14:00 | 19.50 | 79.00 | 3.80 |


## Switch it off

This stack is designed to be optional. There are two ways to switch it off:

| Goal | How |
|---|---|
| Pause syncing, keep the database | Redeploy with `SyncEnabled=false` |
| Remove everything | `sam delete --stack-name <postgres stack name>` |

The main pipeline is unaffected by either.

NOTE: The pause option DOES NOT stop billing for the PostgreSQL instance.

What keeps charging
- The RDS instance: about USD 18 a month on-demand in Sydney which makes up almost all of the cost.
- Its storage: the 20 GB volume is billed whether or not any data changes. Automated backups are small at one day of retention.

## Cost

At the time of this writing, the RDS instance (`db.t4g.micro`, single-AZ, 20 GB gp3) cost roughly USD 18 per month on-demand in the Sydney region. The Lambdas, stream reads and failure queue are negligible at current volume. This stack is intended to be deployed for demonstration and deleted afterwards.

## Limitations

- Single-AZ, one-day backup retention and no read replicas: a demonstration setup, not a production design.
- TLS is required but the server certificate is not verified (`sslmode=require`). A production deployment should also use `verify-full` with the RDS CA bundle, as it checks that the server's certificate was issued by a trusted authority (the RDS certificate authority) and that it matches the database's hostname.
- Only INSERT and MODIFY events are replicated; deletes in DynamoDB are not mirrored.

