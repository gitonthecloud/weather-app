import api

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