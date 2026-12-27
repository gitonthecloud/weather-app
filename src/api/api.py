import json
import os
from decimal import Decimal
from pathlib import Path

import boto3
from boto3.dynamodb.conditions import Key


MAX_POINTS = 96 # approx 24 hours of 15-minute readings

# Construct a dictionary containing url path as key, a tuple containing file contents and
# content type, as value. The result is stored in FILES.
BASE = Path(__file__).parent
ASSETS = {
    '/': ('dashboard.html', 'text/html; charset=utf-8'),
    '/static/style.css': ('static/style.css', 'text/css; charset=utf-8'),
    '/static/app.js': ('static/app.js', 'text/javascript; charset=utf-8'),
    '/static/axes.js': ('static/axes.js', 'text/javascript; charset=utf-8'),
    '/static/chart.umd.js': ('static/chart.umd.js', 'text/javascript; charset=utf-8')
}
FILES = {
    path: ((BASE / name).read_text(encoding='utf-8'), content_type)
    for path, (name, content_type) in ASSETS.items()
}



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

    # rawPath is a field that API Gateway put into the event dictionary
    # when it invokes this lambda function. So is queryStringParameters.
    path = event.get('rawPath', '/')
    params = event.get('queryStringParameters') or {}

    if path in FILES:
        body, content_type = FILES[path]
        return {
            'statusCode': 200,
            'headers': {
                'Content-Type': content_type,
                'Cache-Control': 'public, max-age=300',
            },
            'body': body,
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