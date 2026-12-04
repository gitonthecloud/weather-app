import json
from decimal import Decimal

import boto3
import pytest
from moto import mock_aws

REGION = 'ap-southeast-2'
BUCKET = 'raw-test'
TABLE = 'readings'

SAMPLE = {
    'city': 'Melbourne',
    'current': {
        'time': '2026-12-02T03:15',
        'temperature_2m': 21.4,
        'relative_humidity_2m': 55,
        'wind_speed_10m': 12.3,
    },
}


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


def sqs_event(key, message_id='m1'):
    s3_event = {'Records': [{'s3': {'bucket': {'name': BUCKET}, 'object': {'key': key}}}]}
    return {'Records': [{'messageId': message_id, 'body': json.dumps(s3_event)}]}


def test_ingest_writes_raw_object(aws, monkeypatch):
    import ingest
    monkeypatch.setenv('CITIES', 'Melbourne:-37.81:144.96')
    monkeypatch.setattr(ingest, 'fetch_current', lambda lat, lon: {'current': SAMPLE['current']})

    assert ingest.handler({}, None) == {'written': 1}
    listing = boto3.client('s3').list_objects_v2(Bucket=BUCKET, Prefix='raw/')
    assert listing['KeyCount'] == 1


def test_ingest_fails_when_api_fails(aws, monkeypatch):
    import ingest
    monkeypatch.setenv('CITIES', 'Melbourne:-37.81:144.96')

    def boom(lat, lon):
        raise OSError('api down')

    monkeypatch.setattr(ingest, 'fetch_current', boom)
    with pytest.raises(RuntimeError):
        ingest.handler({}, None)


def test_process_stores_reading(aws):
    import process
    key = 'raw/dt=2026-12-02/melbourne-1.json'
    boto3.client('s3').put_object(Bucket=BUCKET, Key=key, Body=json.dumps(SAMPLE))

    assert process.handler(sqs_event(key), None) == {'batchItemFailures': []}
    item = boto3.resource('dynamodb').Table(TABLE).get_item(
        Key={'city': 'Melbourne', 'observed_at': '2026-12-02T03:15'}
    )['Item']
    assert item['temperature_c'] == Decimal('21.4')


def test_process_reports_bad_message_only(aws):
    import process
    key = 'raw/dt=2026-12-02/bad.json'
    boto3.client('s3').put_object(Bucket=BUCKET, Key=key, Body=json.dumps({'city': 'x'}))

    result = process.handler(sqs_event(key, message_id='bad-1'), None)
    assert result == {'batchItemFailures': [{'itemIdentifier': 'bad-1'}]}
