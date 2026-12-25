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


def put_reading(city, observed_at, temp):
    """Helper to put a reading into the DynamoDB table"""
    boto3.resource('dynamodb').Table(TABLE).put_item(Item={
        'city': city,
        'observed_at': observed_at,
        'temperature_c': Decimal(str(temp)),
        'humidity_pct': Decimal('50'),
        'wind_kmh': Decimal('10'),
    })


def test_api_latest_returns_newest_reading_per_city(aws, monkeypatch):
    """Test that the /api/latest endpoint returns the latest reading for each city"""
    import api
    monkeypatch.setenv('CITIES', 'Melbourne,Sydney')
    put_reading('Melbourne', '2026-12-02T03:00', 20)
    put_reading('Melbourne', '2026-12-02T03:15', 21)

    resp = api.handler({'rawPath': '/api/latest'}, None)
    body = json.loads(resp['body'])

    assert resp['statusCode'] == 200
    assert [r['observed_at'] for r in body['readings']] == ['2026-12-02T03:15']


def test_api_history_is_oldest_first(aws, monkeypatch):
    """Test that the /api/history endpoint returns readings in ascending order"""
    import api
    monkeypatch.setenv('CITIES', 'Melbourne')
    put_reading('Melbourne', '2026-12-02T03:00', 20)
    put_reading('Melbourne', '2026-12-02T03:15', 21)

    event = {'rawPath': '/api/history', 'queryStringParameters': {'city': 'Melbourne'}}
    body = json.loads(api.handler(event, None)['body'])

    assert [r['observed_at'] for r in body['readings']] == [
        '2026-12-02T03:00',
        '2026-12-02T03:15',
    ]


def test_api_rejects_unknown_city(aws, monkeypatch):
    """Test that the /api/history endpoint rejects unknown cities"""
    import api
    monkeypatch.setenv('CITIES', 'Melbourne')
    event = {'rawPath': '/api/history', 'queryStringParameters': {'city': 'Atlantis'}}
    assert api.handler(event, None)['statusCode'] == 400


def test_dashboard_is_served_at_root(aws, monkeypatch):
    """Test that the dashboard is served at the root path"""
    import api
    monkeypatch.setenv('CITIES', 'Melbourne')
    resp = api.handler({'rawPath': '/'}, None)
    assert resp['statusCode'] == 200
    assert 'text/html' in resp['headers']['Content-Type']

def test_static_assets_are_served(aws, monkeypatch):
    import api
    monkeypatch.setenv('CITIES', 'Melbourne')
    css = api.handler({'rawPath': '/static/style.css'}, None)
    js = api.handler({'rawPath': '/static/app.js'}, None)
    assert css['statusCode'] == 200 and 'text/css' in css['headers']['Content-Type']
    assert js['statusCode'] == 200 and 'javascript' in js['headers']['Content-Type']