import json
import os
from decimal import Decimal
from pathlib import Path

import boto3
from boto3.dynamodb.conditions import Key

DASHBOARD = Path(__file__).with_name('dashboard.html').read_text(encoding='utf-8')
MAX_POINTS = 96 # approx 24 hours of 15-minute readings


def cities() -> list[str]:
    """Returns a list of cities from comma-separated environment variable CITIES"""
    return [c.strip() for c in os.environ['CITIES'].split(',')]


def _default(value) -> float:
    """Custom JSON serializer: from Decimal to float"""
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(f'Cannot serialise {type(value)}')


def _json(body, status=200) -> dict:
    """Returns a JSON response with the given body and status code"""
    return {
        'statusCode': status,
        'headers': {
            'Content-Type': 'application/json',
            'Cache-Control': 'public, max-age=60',
        },
    'body': json.dumps(body, default=_default),
    }


def latest(table) -> list[dict]:
    """Returns the latest reading for each city in the given DynamoDB table"""
    readings = []
    for city in cities():
        resp = table.query(
            KeyConditionExpression=Key('city').eq(city),
            ScanIndexForward=False,
            Limit=1,
        )
        readings.extend(resp['Items'])
    return readings


def history(table, city) -> list[dict]:
    """Returns up to MAX_POINTS historical readings for the given city in the given DynamoDB table"""
    resp = table.query(
        KeyConditionExpression=Key('city').eq(city),
        ScanIndexForward=False,
        Limit=MAX_POINTS,
    )
    return list(reversed(resp['Items']))


def handler(event, context):
    """lambda function to serve API requests"""
    path = event.get('rawPath', '/')
    params = event.get('queryStringParameters') or {}

    if path == '/':
        return {
            'statusCode': 200,
            'headers': {
                'Content-Type': 'text/html; charset=utf-8',
                'Cache-Control': 'public, max-age=300',
            },
            'body': DASHBOARD,
        }

    table = boto3.resource('dynamodb').Table(os.environ['TABLE_NAME'])

    if path == '/api/latest':
        return _json({'readings': latest(table)})

    if path == '/api/history':
        city = params.get('city')
        if city not in cities():
            return _json({'error': 'city must be one of: ' + ', '.join(cities())}, 400)
        return _json({'city': city, 'readings': history(table, city)})

    return _json({'error': 'not found'}, 404)