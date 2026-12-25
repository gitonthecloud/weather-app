import boto3
import pytest
import ingest

from helper import BUCKET, SAMPLE


def test_ingest_writes_raw_object(aws, monkeypatch):
    monkeypatch.setenv('CITIES', 'Melbourne:-37.81:144.96')
    monkeypatch.setattr(ingest, 'fetch_current', lambda lat, lon: {'current': SAMPLE['current']})

    assert ingest.handler({}, None) == {'written': 1}
    listing = boto3.client('s3').list_objects_v2(Bucket=BUCKET, Prefix='raw/')
    assert listing['KeyCount'] == 1


def test_ingest_fails_when_api_fails(aws, monkeypatch):
    monkeypatch.setenv('CITIES', 'Melbourne:-37.81:144.96')

    def boom(lat, lon):
        raise OSError('api down')

    monkeypatch.setattr(ingest, 'fetch_current', boom)
    with pytest.raises(RuntimeError):
        ingest.handler({}, None)
