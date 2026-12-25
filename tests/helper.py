import json
import boto3
from decimal import Decimal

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


def sqs_event(key, message_id='m1'):
    """ helper function that creates a sqs event dictionary """
    s3_event = {'Records': [{'s3': {'bucket': {'name': BUCKET}, 'object': {'key': key}}}]}
    return {'Records': [{'messageId': message_id, 'body': json.dumps(s3_event)}]}


def put_reading(city, observed_at, temp):
    """Helper to put a reading into the DynamoDB table"""
    boto3.resource('dynamodb').Table(TABLE).put_item(Item={
        'city': city,
        'observed_at': observed_at,
        'temperature_c': Decimal(str(temp)),
        'humidity_pct': Decimal('50'),
        'wind_kmh': Decimal('10'),
    })