import json
import api
import re
from pathlib import Path
from helper import put_reading


def test_api_latest_returns_newest_reading_per_city(aws, monkeypatch):
    """Test that the /api/latest endpoint returns the latest reading for each city"""
    monkeypatch.setenv('CITIES', 'Melbourne,Sydney')
    put_reading('Melbourne', '2026-12-02T03:00', 20)
    put_reading('Melbourne', '2026-12-02T03:15', 21)

    resp = api.handler({'rawPath': '/api/latest'}, None)
    body = json.loads(resp['body'])

    assert resp['statusCode'] == 200
    assert [r['observed_at'] for r in body['readings']] == ['2026-12-02T03:15']


def test_api_history_is_oldest_first(aws, monkeypatch):
    """Test that the /api/history endpoint returns readings in ascending order"""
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
    monkeypatch.setenv('CITIES', 'Melbourne')
    event = {'rawPath': '/api/history', 'queryStringParameters': {'city': 'Atlantis'}}
    assert api.handler(event, None)['statusCode'] == 400


def test_unknown_and_traversal_paths_return_404(aws, monkeypatch):
    monkeypatch.setenv('CITIES', 'Melbourne')
    for path in ['/static/abcdef.txt', '/static/../api.py', '/nope']:
        assert api.handler({'rawPath': path}, None)['statusCode'] == 404


def test_every_served_asset_has_an_http_api_route():
    template = (Path(__file__).parent.parent / 'template.yaml').read_text()
    for path in api.FILES:
        assert re.search(rf'^\s*Path: {re.escape(path)}\s*$', template, re.M), path