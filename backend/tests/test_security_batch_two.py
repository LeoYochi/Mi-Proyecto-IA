from datetime import datetime, timedelta

from sqlalchemy import select

from app import database, main
from app.models import Reset, Session, User
from app.security import digest
from conftest import signin


ORIGIN = 'http://localhost:5173'


def test_login_lock_keeps_original_deadline_and_resets_on_expiry(client, monkeypatch):
    moment = datetime(2040, 1, 1)
    monkeypatch.setattr(main, 'now', lambda: moment)
    data = {'workshop': 'uno', 'email': 'u2@example.com', 'password': 'invalida'}
    for _ in range(5):
        assert client.post('/api/auth/login', json=data).status_code == 401
    deadline = moment + timedelta(minutes=15)
    moment += timedelta(minutes=14)
    assert client.post('/api/auth/login', json=data).status_code == 401
    with database.SessionLocal() as db:
        user = db.get(User, 2)
        assert (user.failures, user.locked_until) == (5, deadline)
    moment = deadline + timedelta(seconds=1)
    assert client.post('/api/auth/login', json=data).status_code == 401
    with database.SessionLocal() as db:
        user = db.get(User, 2)
        assert (user.failures, user.locked_until) == (1, None)


def test_recovery_cooldown_preserves_link_and_success_consumes_all(client, monkeypatch):
    moment = datetime(2040, 1, 1)
    monkeypatch.setattr(main, 'now', lambda: moment)
    sent = []
    monkeypatch.setattr(main, 'mail_reset', lambda email, token: sent.append(token))
    data = {'workshop': 'uno', 'email': 'u2@example.com'}
    assert client.post('/api/auth/forgot-password', json=data).status_code == 202
    moment += timedelta(seconds=30)
    assert client.post('/api/auth/forgot-password', json=data).status_code == 202
    assert len(sent) == 1
    moment += timedelta(minutes=2)
    assert client.post('/api/auth/forgot-password', json=data).status_code == 202
    assert len(sent) == 2
    with database.SessionLocal() as db:
        assert not db.scalar(select(Reset).where(Reset.token_hash == digest(sent[0]))).used
    assert client.post('/api/auth/reset-password', json={'token': sent[0], 'password': 'Nueva123'}).status_code == 204
    assert client.post('/api/auth/reset-password', json={'token': sent[1], 'password': 'Nueva456'}).status_code == 400


def test_inactive_workshop_revokes_sessions_and_only_admin_can_restore_own_workshop(client):
    other = signin(client, 3, 'dos')
    customer = signin(client, 2)
    admin = signin(client)
    assert client.post('/api/talleres/1/desactivar', headers=admin).status_code == 200
    for headers in (admin, customer):
        assert client.get('/api/me', headers=headers).status_code == 401
    with database.SessionLocal() as db:
        stale = db.scalars(select(Session).where(Session.user_id.in_([1, 2]))).all()
        assert stale and all(session.revoked for session in stale)
    assert client.get('/api/me', headers=other).status_code == 200
    assert client.post('/api/auth/login', json={'workshop': 'uno', 'email': 'u2@example.com',
                                              'password': 'Clave123'}).status_code == 401
    restricted = signin(client)
    assert client.get('/api/me', headers=restricted).json()['workshop_status'] == 'inactivo'
    assert len(client.get('/api/me/sessions', headers=restricted).json()) == 1
    assert client.get('/api/clients', headers=restricted).status_code == 403
    assert client.get('/api/talleres', headers=restricted).status_code == 403
    assert client.post('/api/talleres/2/reactivar', headers=restricted).status_code == 404
    csrf = {'Origin': ORIGIN, 'X-CSRF-Token': client.cookies['csrf']}
    assert client.post('/api/auth/refresh', headers=csrf).status_code == 401
    assert client.post('/api/auth/logout', headers=csrf).status_code == 204
    restricted = signin(client)
    assert client.post('/api/talleres/1/reactivar', headers=restricted).status_code == 200
    assert client.get('/api/clients', headers=restricted).status_code == 200
