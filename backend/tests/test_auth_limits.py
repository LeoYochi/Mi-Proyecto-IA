from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import database, main
from app.models import Audit, User
from conftest import authenticate, provision_code
from test_totp import TIME, authorize, bind


def test_lock_is_persistent_generic_and_expires(client, monkeypatch):
    moment = TIME.replace(tzinfo=None)
    monkeypatch.setattr(main, 'now', lambda: moment)
    settings = main.settings
    monkeypatch.setattr(settings, 'auth_max_failures', 3)
    monkeypatch.setattr(settings, 'auth_lock_minutes', 2)
    payload = {'email': 'u1@example.com', 'password': 'incorrecta'}
    authenticator = bind(client, authorize())
    started = client.post('/api/auth/login', json=payload | {'password': 'Clave123'})
    assert started.status_code == 200
    assert 'set-cookie' not in started.headers and 'access_token' not in started.json()
    assert client.get('/api/me').status_code == 401
    challenge = {'challenge': started.json()['challenge'], 'code': authenticator.at(TIME)}
    assert client.post('/api/auth/login', json=payload).status_code == 401
    invalid = '000000' if challenge['code'] != '000000' else '000001'
    for _ in range(2):
        assert client.post('/api/auth/login/verify', json=challenge | {'code': invalid}).status_code == 401
    with database.SessionLocal() as db:
        assert db.get(User, 1).locked_until == moment + timedelta(minutes=2)
        assert db.get(User, 1).active
        assert len(db.scalars(select(Audit).where(Audit.action == 'login.locked', Audit.actor_id == 1)).all()) == 1
        assert len(db.scalars(select(Audit).where(Audit.action == 'login.failed', Audit.actor_id == 1)).all()) == 3

    moment += timedelta(seconds=30)
    payload['password'] = 'Clave123'
    challenge['code'] = authenticator.at(TIME + timedelta(seconds=30))
    with TestClient(main.create_api(settings), client=('192.0.2.15', 50000)) as restarted:
        blocked = restarted.post('/api/auth/login', json=payload)
        unknown = restarted.post('/api/auth/login', json=payload | {'email': 'unknown@example.com'})
        assert blocked.status_code == unknown.status_code == 401
        assert blocked.json() == unknown.json()
        assert restarted.post('/api/auth/login/verify', json=challenge).json() == blocked.json()
        assert 'Retry-After' not in blocked.headers
        moment += timedelta(seconds=90)
        assert authenticate(restarted, payload['email'], authenticator.at(TIME + timedelta(minutes=2))).status_code == 200

    with database.SessionLocal() as db:
        assert (db.get(User, 1).failures, db.get(User, 1).locked_until) == (0, None)


def test_success_clears_failures_in_same_workshop_only(client):
    for email in ('u1@example.com', 'u3@example.com'):
        assert client.post('/api/auth/login', json={'email': email, 'password': 'incorrecta'}).status_code == 401
    assert authenticate(client, 'u1@example.com', provision_code(1)).status_code == 200
    with database.SessionLocal() as db:
        assert (db.get(User, 1).failures, db.get(User, 3).failures) == (0, 1)


def test_ip_retry_window_separates_login_from_enrollment(client, monkeypatch):
    moment = TIME.replace(tzinfo=None)
    monkeypatch.setattr(main, 'now', lambda: moment)
    monkeypatch.setattr(main.settings, 'auth_ip_max_requests', 2)
    monkeypatch.setattr(main.settings, 'auth_ip_window_minutes', 2)
    login = {'email': 'unknown@example.com', 'password': 'incorrecta'}
    started = client.post('/api/auth/login', json={'email': 'u1@example.com', 'password': 'Clave123'})
    assert started.status_code == 200
    assert client.post('/api/auth/login/verify', json={'challenge': started.json()['challenge'], 'code': '123456'}).status_code == 401
    moment += timedelta(seconds=45)
    blocked = client.post('/api/auth/login', json=login | {'email': 'u1@example.com'})
    assert (blocked.status_code, blocked.headers['Retry-After']) == (429, '75')
    with TestClient(main.app, client=('192.0.2.16', 50000)) as another_ip:
        assert another_ip.post('/api/auth/login', json=login).status_code == 401

    enrollment = {'token': 'a' * 43}
    assert client.post('/api/auth/totp/setup', json=enrollment).status_code == 401
    assert client.post('/api/auth/totp/confirm', json=enrollment | {'code': '123456'}).status_code == 401
    assert client.post('/api/auth/totp/setup', json=enrollment).status_code == 429
    moment += timedelta(seconds=75)
    assert client.post('/api/auth/login', json=login).status_code == 401


def test_challenge_is_single_use_and_expires_or_cancels(client, monkeypatch):
    moment = TIME.replace(tzinfo=None)
    monkeypatch.setattr(main, 'now', lambda: moment)
    authenticator = bind(client, authorize())
    credentials = {'email': 'u1@example.com', 'password': 'Clave123'}

    def start():
        response = client.post('/api/auth/login', json=credentials)
        assert response.status_code == 200
        return {'challenge': response.json()['challenge']}

    expired, canceled = start(), start()
    assert client.post('/api/auth/login/cancel', json=canceled).status_code == 204
    moment += timedelta(minutes=3)
    code = authenticator.at(TIME + timedelta(minutes=3))
    for challenge in (expired, canceled):
        assert client.post('/api/auth/login/verify', json=challenge | {'code': code}).status_code == 401
    valid = start() | {'code': code}
    assert client.post('/api/auth/login/verify', json=valid).status_code == 200
    assert client.post('/api/auth/login/verify', json=valid).status_code == 401


def test_login_choice_is_bound_to_password_verified_workshops(client):
    with database.SessionLocal.begin() as db:
        db.get(User, 3).email = 'u1@example.com'
    credentials = {'email': 'u1@example.com', 'password': 'Clave123'}
    first = client.post('/api/auth/login', json=credentials).json()
    second = client.post('/api/auth/login', json=credentials).json()
    choices = {workshop['name']: workshop['id'] for workshop in first['workshops']}
    assert choices.keys() == {'Uno', 'Dos'}
    verify = {'challenge': first['challenge'], 'code': provision_code(3)}
    assert client.post('/api/auth/login/verify', json=verify).status_code == 401
    assert client.post('/api/auth/login/verify', json=verify | {'workshop_choice': second['workshops'][0]['id']}).status_code == 401
    result = client.post('/api/auth/login/verify', json=verify | {'workshop_choice': choices['Dos']})
    assert result.status_code == 200
    assert result.json()['user']['workshop_id'] == 2
