from conftest import authenticate

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pyotp
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app import database, main
from app.config import settings
from app.enroll_authenticator import issue_authorization
from app.models import Base, Client, Session, User, UserAuthenticator
from app.security import digest
from app.totp import consume_code, encrypt_secret, generate_secret, matching_step


TIME = datetime.now(timezone.utc).replace(second=0, microsecond=0) + timedelta(minutes=2)


def authorize(email='u1@example.com'):
    with database.SessionLocal.begin() as db:
        return issue_authorization(db, main.totp_cipher(settings), 'uno', email)


def bind(client, token):
    response = client.post('/api/auth/totp/setup', json={'token': token})
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'no-store'
    assert client.post('/api/auth/totp/setup', json={'token': token}).status_code == 401
    totp = pyotp.TOTP(response.json()['secret'])
    payload = {'token': token, 'code': totp.at(TIME)}
    response = client.post('/api/auth/totp/confirm', json=payload)
    assert response.status_code == 204
    assert 'set-cookie' not in response.headers
    assert client.post('/api/auth/totp/confirm', json=payload).status_code == 401
    return totp


def login(client, code, email='u1@example.com'):
    return authenticate(client, email, code)


def test_enrollment_login_replay_and_recovery(client, monkeypatch):
    monkeypatch.setattr(main, 'now', lambda: TIME.replace(tzinfo=None))
    assert client.post('/api/auth/totp/setup', json={'email': 'u1@example.com'}).status_code == 422
    assert client.post('/api/auth/totp/setup', json={'token': 'a' * 43}).status_code == 401
    original = bind(client, authorize())
    assert login(client, original.at(TIME)).status_code == 401
    assert login(client, original.at(TIME - timedelta(seconds=60))).status_code == 401
    assert login(client, original.at(TIME), email='u3@example.com').status_code == 401
    assert client.post('/api/auth/login', json={'email': 'u1@example.com', 'code': '123456'}).status_code == 422
    assert client.post('/api/auth/forgot-password', json={'email': 'u1@example.com'}).status_code == 404
    assert client.post('/api/auth/reset-password', json={'token': 'a' * 43, 'password': 'Clave123'}).status_code == 404

    second = TIME + timedelta(seconds=30)
    monkeypatch.setattr(main, 'now', lambda: second.replace(tzinfo=None))
    response = login(client, original.at(second))
    assert response.status_code == 200
    assert login(client, original.at(second)).status_code == 401
    header = {'Authorization': 'Bearer ' + response.json()['access_token']}
    assert client.get('/api/me', headers=header).status_code == 200

    monkeypatch.setattr(main, 'now', lambda: TIME.replace(tzinfo=None))
    replacement = bind(client, authorize())
    assert original.secret != replacement.secret
    assert client.get('/api/me', headers=header).status_code == 401
    monkeypatch.setattr(main, 'now', lambda: second.replace(tzinfo=None))
    assert login(client, original.at(second)).status_code == 401
    assert login(client, replacement.at(second)).status_code == 200


def test_expired_authorization_and_suspended_client(client, monkeypatch):
    monkeypatch.setattr(main, 'now', lambda: TIME.replace(tzinfo=None))
    authorization = authorize('u2@example.com')
    monkeypatch.setattr(main, 'now', lambda: (TIME + timedelta(minutes=16)).replace(tzinfo=None))
    assert client.post('/api/auth/totp/setup', json={'token': authorization}).status_code == 401
    monkeypatch.setattr(main, 'now', lambda: TIME.replace(tzinfo=None))
    totp = bind(client, authorize('u2@example.com'))
    with database.SessionLocal.begin() as db:
        db.add(Client(workshop_id=1, user_id=2, name='Cliente suspendido', email='u2@example.com',
                      phone='5512345678', status='suspendido'))
    second = TIME + timedelta(seconds=30)
    monkeypatch.setattr(main, 'now', lambda: second.replace(tzinfo=None))
    assert login(client, totp.at(second), 'u2@example.com').status_code == 401
    with database.SessionLocal.begin() as db:
        assert db.scalar(select(Session).where(Session.user_id == 2)) is None
        db.get(User, 2).active = False
    assert login(client, totp.at(second), 'u2@example.com').status_code == 401


def test_matching_step_rejects_future_and_malformed_codes():
    secret = 'GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ'
    totp = pyotp.TOTP(secret)
    assert matching_step(secret, totp.at(TIME), TIME) == totp.timecode(TIME)
    assert matching_step(secret, 'abcdef', TIME) is None
    assert matching_step(secret, totp.at(TIME + timedelta(seconds=30)), TIME) is None


def test_legacy_session_cannot_access_or_refresh(client):
    with database.SessionLocal.begin() as db:
        session = Session(id='legacy', user_id=1, refresh_hash=digest('legacy-refresh'),
                          csrf_hash=digest('legacy-csrf'), expires_at=main.now() + timedelta(days=1),
                          agent='legacy')
        db.add(session)
        bearer = main.token(db.get(User, 1), session)
    assert client.get('/api/me', headers={'Authorization': f'Bearer {bearer}'}).status_code == 401
    client.cookies.set('refresh', 'legacy-refresh', path='/api/auth')
    response = client.post('/api/auth/refresh', headers={
        'Origin': 'http://localhost:5173', 'X-CSRF-Token': 'legacy-csrf',
    })
    assert response.status_code == 401


def test_concurrent_consumption_accepts_once(client, tmp_path):
    engine = create_engine(f'sqlite:///{tmp_path / "totp.sqlite"}')
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    cipher = main.totp_cipher(settings)
    secret = generate_secret()
    with factory.begin() as db:
        db.add(UserAuthenticator(user_id=1, encrypted_secret=encrypt_secret(cipher, 1, secret), last_accepted_step=-1))

    barrier = Barrier(2)

    def attempt():
        with factory.begin() as db:
            credential = db.get(UserAuthenticator, 1)
            assert credential.last_accepted_step == -1
            barrier.wait(timeout=5)
            return consume_code(db, cipher, 1, pyotp.TOTP(secret).at(TIME), TIME)

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: attempt(), range(2))) == [False, True]
    engine.dispose()
