import base64
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.access import COOKIE
from tests.test_backend import Fake


def client(tmp_path, monkeypatch, password='open sesame'):
    if password is None:
        monkeypatch.delenv('APP_PASSWORD', raising=False)
    else:
        monkeypatch.setenv('APP_PASSWORD', password)
    return TestClient(create_app(tmp_path, Fake()), follow_redirects=False)


def basic(password, user='prof'):
    return {'Authorization': 'Basic ' + base64.b64encode(f'{user}:{password}'.encode()).decode()}


def test_unset_password_leaves_local_use_unchanged(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch, None)
    assert c.get('/').status_code == 200
    assert c.get('/static/app.js').status_code == 200
    assert c.post('/api/sessions', json={'participants': ['A', 'B']}).status_code == 200
    assert c.get('/login').status_code == 404


@pytest.mark.parametrize('path', ['/api/config', '/api/sessions', '/api/sessions/x/export'])
def test_api_refused_without_login(tmp_path, monkeypatch, path):
    r = client(tmp_path, monkeypatch).get(path)
    assert r.status_code == 401 and 'Basic' in r.headers['www-authenticate']


def test_writes_refused_without_login(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    assert c.post('/api/sessions', json={'participants': ['A', 'B']}).status_code == 401
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize('path', ['/', '/static/app.js', '/static/style.css', '/index.html', '/recorder-worklet.js'])
def test_pages_and_assets_redirect_to_login(tmp_path, monkeypatch, path):
    r = client(tmp_path, monkeypatch).get(path)
    assert r.status_code == 303 and r.headers['location'].startswith('/login?next=')


def test_link_preview_stays_public(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    page = c.get('/login', headers={'x-forwarded-proto': 'https'})
    assert page.status_code == 200
    assert 'content="https://testserver/static/og.png"' in page.text
    assert c.get('/static/og.png').status_code == 200
    assert c.get('/static/favicon.svg').status_code == 200


def test_cookie_login_flow(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    wrong = c.post('/login', data={'password': 'nope', 'next': '/'})
    assert wrong.status_code == 401 and COOKIE not in wrong.cookies
    ok = c.post('/login', data={'password': 'open sesame', 'next': '/?session=abc'})
    assert ok.status_code == 303 and ok.headers['location'] == '/?session=abc'
    assert 'httponly' in ok.headers['set-cookie'].lower()
    assert c.get('/').status_code == 200
    assert c.get('/static/app.js').status_code == 200
    assert c.post('/api/sessions', json={'participants': ['A', 'B']}).status_code == 200
    assert c.get('/login').status_code == 303


def test_cookie_is_secure_over_https(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    ok = c.post('/login', data={'password': 'open sesame'}, headers={'x-forwarded-proto': 'https'})
    assert 'secure' in ok.headers['set-cookie'].lower()


@pytest.mark.parametrize('target', ['https://evil.example/', '//evil.example/', '/\\evil.example'])
def test_login_never_redirects_off_site(tmp_path, monkeypatch, target):
    ok = client(tmp_path, monkeypatch).post('/login', data={'password': 'open sesame', 'next': target})
    assert ok.headers['location'] == '/'


def test_basic_auth_for_scripts(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    assert c.get('/api/config', headers=basic('open sesame')).status_code == 200
    assert c.get('/api/config', headers=basic('wrong')).status_code == 401
    assert c.get('/api/config', headers={'Authorization': 'Basic !!!'}).status_code == 401


def test_forged_or_old_cookie_refused(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    c.cookies.set(COOKIE, 'forged')
    assert c.get('/api/sessions').status_code == 401
    c.post('/login', data={'password': 'open sesame'})
    # A new password signs out cookies issued under the old one.
    monkeypatch.setenv('APP_PASSWORD', 'rotated')
    rotated = TestClient(create_app(tmp_path, Fake()), follow_redirects=False, cookies=c.cookies)
    assert rotated.get('/api/sessions').status_code == 401


def test_host_check_still_applies(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    assert c.get('/login', headers={'host': 'other.example'}).status_code == 400
