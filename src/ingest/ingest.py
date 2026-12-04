import json
import logging
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import boto3

logger = logging.getLogger()
logger.setLevel(os.environ.get('LOG_LEVEL', 'INFO'))

API_URL = 'https://api.open-meteo.com/v1/forecast'


def parse_cities(raw):
    cities = []
    for item in raw.split(','):
        name, lat, lon = item.split(':')
        cities.append((name.strip(), float(lat), float(lon)))
    return cities


def fetch_current(lat, lon):
    query = urllib.parse.urlencode({
        'latitude': lat,
        'longitude': lon,
        'current': 'temperature_2m,relative_humidity_2m,wind_speed_10m',
    })
    with urllib.request.urlopen(f'{API_URL}?{query}', timeout=10) as resp:
        return json.load(resp)


def handler(event, context):
    s3 = boto3.client('s3')
    bucket = os.environ['RAW_BUCKET']
    now = datetime.now(timezone.utc)
    written, failed = 0, []

    for name, lat, lon in parse_cities(os.environ['CITIES']):
        try:
            payload = fetch_current(lat, lon)
            payload['city'] = name
            key = f'raw/dt={now:%Y-%m-%d}/{name.lower()}-{now:%Y%m%dT%H%M%S}.json'
            s3.put_object(
                Bucket=bucket,
                Key=key,
                Body=json.dumps(payload).encode('utf-8'),
                ContentType='application/json',
            )
            written += 1
        except Exception:
            logger.exception('Ingest failed for %s', name)
            failed.append(name)

    logger.info('Ingest complete: written=%d failed=%s', written, failed)
    if failed:
        raise RuntimeError(f'Ingest failed for: {failed}')
    return {'written': written}
