import json
import boto3
import process
from decimal import Decimal
from helper import BUCKET, SAMPLE, TABLE, sqs_event


def test_process_stores_reading(aws):
    key = 'raw/dt=2026-12-02/melbourne-1.json'
    boto3.client('s3').put_object(Bucket=BUCKET, Key=key, Body=json.dumps(SAMPLE))

    assert process.handler(sqs_event(key), None) == {'batchItemFailures': []}
    item = boto3.resource('dynamodb').Table(TABLE).get_item(
        Key={'city': 'Melbourne', 'observed_at': '2026-12-02T03:15'}
    )['Item']
    assert item['temperature_c'] == Decimal('21.4')


def test_process_reports_bad_message_only(aws):
    key = 'raw/dt=2026-12-02/bad.json'
    boto3.client('s3').put_object(Bucket=BUCKET, Key=key, Body=json.dumps({'city': 'x'}))

    result = process.handler(sqs_event(key, message_id='bad-1'), None)
    assert result == {'batchItemFailures': [{'itemIdentifier': 'bad-1'}]}
