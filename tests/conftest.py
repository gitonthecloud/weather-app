# This specific file is automatically recognised by pytest where shared fixtures can be
# defined.

# How the lookup works:
# * A conftest.py applies to its own folder and every folder below it. One in tests/ covers
#   all tests there. One in tests/api/ would cover only that subfolder.
# * Fixtures in a closer conftest.py override same-named ones further up. That lets a
#   subfolder customise a shared fixture.
# * Fixtures defined directly in a test file are only visible to that file.

import boto3
import pytest
from moto import mock_aws
from helper import BUCKET, REGION, TABLE

@pytest.fixture
def aws(monkeypatch):
    monkeypatch.setenv('AWS_DEFAULT_REGION', REGION)
    monkeypatch.setenv('AWS_ACCESS_KEY_ID', 'test')
    monkeypatch.setenv('AWS_SECRET_ACCESS_KEY', 'test')
    monkeypatch.setenv('TABLE_NAME', TABLE)
    monkeypatch.setenv('RAW_BUCKET', BUCKET)
    with mock_aws():
        boto3.client('s3').create_bucket(
            Bucket=BUCKET,
            CreateBucketConfiguration={'LocationConstraint': REGION},
        )
        boto3.client('dynamodb').create_table(
            TableName=TABLE,
            BillingMode='PAY_PER_REQUEST',
            AttributeDefinitions=[
                {'AttributeName': 'city', 'AttributeType': 'S'},
                {'AttributeName': 'observed_at', 'AttributeType': 'S'},
            ],
            KeySchema=[
                {'AttributeName': 'city', 'KeyType': 'HASH'},
                {'AttributeName': 'observed_at', 'KeyType': 'RANGE'},
            ],
        )
        yield

