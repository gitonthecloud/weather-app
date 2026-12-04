import json
import logging
import os
from decimal import Decimal
from urllib.parse import unquote_plus

import boto3

logger = logging.getLogger()
logger.setLevel(os.environ.get('LOG_LEVEL', 'INFO'))


def transform(payload):
    current = payload['current']
    return {
        'city': payload['city'],
        'observed_at': current['time'],
        'temperature_c': Decimal(str(current['temperature_2m'])),
        'humidity_pct': Decimal(str(current['relative_humidity_2m'])),
        'wind_kmh': Decimal(str(current['wind_speed_10m'])),
    }


def handler(event, context):
    s3 = boto3.client('s3')
    table = boto3.resource('dynamodb').Table(os.environ['TABLE_NAME'])
    failures = []

    for record in event['Records']:
        try:
            body = json.loads(record['body'])
            for s3_record in body.get('Records', []):
                bucket = s3_record['s3']['bucket']['name']
                key = unquote_plus(s3_record['s3']['object']['key'])
                obj = s3.get_object(Bucket=bucket, Key=key)
                item = transform(json.load(obj['Body']))
                table.put_item(Item=item)
                logger.info('Stored %s %s', item['city'], item['observed_at'])
        except Exception:
            logger.exception('Failed to process message %s', record['messageId'])
            failures.append({'itemIdentifier': record['messageId']})

    return {'batchItemFailures': failures}
