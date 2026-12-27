import api
import re

def test_dashboard_is_served_at_root(aws, monkeypatch):
    """Test that the dashboard is served at the root path"""
    monkeypatch.setenv('CITIES', 'Melbourne')
    resp = api.handler({'rawPath': '/'}, None)
    assert resp['statusCode'] == 200
    assert 'text/html' in resp['headers']['Content-Type']

def test_dashboard_static_assets_are_served(aws, monkeypatch):
    monkeypatch.setenv('CITIES', 'Melbourne')
    css = api.handler({'rawPath': '/static/style.css'}, None)
    js = api.handler({'rawPath': '/static/app.js'}, None)
    assert css['statusCode'] == 200 and 'text/css' in css['headers']['Content-Type']
    assert js['statusCode'] == 200 and 'javascript' in js['headers']['Content-Type']


def test_dashboard_references_only_assets_the_api_serves(aws, monkeypatch):
    monkeypatch.setenv('CITIES', 'Melbourne')
    html = api.handler({'rawPath': '/'}, None)['body']

    # matches HTML href or src attributes whose values start with /static/.
    referenced = re.findall(r"(?:href|src)='(/static/[^']+)'", html)
    
    assert referenced
    for path in referenced:
        assert api.handler({'rawPath': path}, None)['statusCode'] == 200

