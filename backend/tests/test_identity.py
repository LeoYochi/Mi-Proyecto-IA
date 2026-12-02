from datetime import timedelta
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from app.security import passwords, digest, validate_password
from app.models import Reset, User
from app.database import db_session
from app.main import app, now
from conftest import signin

def test_login_without_workshop_uses_configured_tenant(client, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, 'login_workshop_slug', 'uno')
    response = client.post('/api/auth/login', json={'email': 'u1@example.com', 'password': 'Clave123'})
    assert response.status_code == 200
    assert response.json()['user']['workshop_id'] == 1
    assert response.json()['user']['id'] == 1

def test_password_hash_and_policy():
    hashed = passwords.hash('Clave123')
    assert hashed.startswith('$argon2id$')
    assert passwords.verify('Clave123', hashed)
    assert not passwords.verify('incorrecta', hashed)
    with pytest.raises(HTTPException): validate_password('corta')
    assert digest('token') != 'token'

def test_auth_tenant_and_rbac(client):
    assert client.get('/api/users').status_code == 401
    headers = signin(client)
    result = client.get('/api/users', headers=headers)
    assert result.status_code == 200
    assert result.json()['total'] == 2
    assert client.get('/api/users/3', headers=headers).status_code == 404
    assert client.get('/api/users', headers=signin(client, 2)).status_code == 403

def test_duplicate_and_last_admin(client):
    headers = signin(client)
    payload = {'name': 'Nuevo técnico', 'email': 'nuevo@example.com', 'role': 'technician', 'password': 'Clave123'}
    assert client.post('/api/users', headers=headers, json=payload).status_code == 201
    assert client.post('/api/users', headers=headers, json=payload).status_code == 409
    assert client.post('/api/users', headers=headers, json={**payload, 'role': 'system'}).status_code == 422
    assert client.post('/api/users', headers=headers, json={**payload, 'name': '   '}).status_code == 422
    assert client.put('/api/users/1', headers=headers, json={'name': 'Admin', 'email': 'u1@example.com', 'role': 'admin', 'active': False}).status_code == 409

def test_refresh_csrf_and_logout_revokes_access(client):
    headers = signin(client)
    assert client.post('/api/auth/refresh').status_code == 403
    csrf = client.cookies['csrf']
    cookie_headers = {'Origin': 'http://localhost:5173', 'X-CSRF-Token': csrf}
    old_refresh = client.cookies['refresh']
    refreshed = client.post('/api/auth/refresh', headers=cookie_headers)
    assert refreshed.status_code == 200
    assert client.cookies['refresh'] != old_refresh
    cookie_headers['X-CSRF-Token'] = client.cookies['csrf']
    assert client.post('/api/auth/logout', headers=cookie_headers).status_code == 204
    assert client.get('/api/me', headers=headers).status_code == 401

def test_password_change_revokes_sessions(client):
    headers = signin(client)
    assert client.put('/api/me/password', headers=headers, json={'current_password': 'incorrecta', 'password': 'Nueva123'}).status_code == 400
    assert client.put('/api/me/password', headers=headers, json={'current_password': 'Clave123', 'password': 'Nueva123'}).status_code == 204
    assert client.get('/api/me', headers=headers).status_code == 401

def test_single_use_reset_and_generic_recovery(client):
    headers = signin(client)
    generator = app.dependency_overrides[db_session]()
    db = next(generator)
    db.add(Reset(user_id=1, token_hash=digest('secret-token-with-enough-length'), expires_at=now()+timedelta(minutes=20))); db.commit(); generator.close()
    payload = {'token': 'secret-token-with-enough-length', 'password': 'Nueva123'}
    assert client.post('/api/auth/reset-password', json=payload).status_code == 204
    assert client.post('/api/auth/reset-password', json=payload).status_code == 400
    assert client.get('/api/me', headers=headers).status_code == 401
    assert client.post('/api/auth/forgot-password', json={'workshop': 'uno', 'email': 'missing@example.com'}).status_code == 202

def test_lockout_and_permission_restrictions(client):
    for _ in range(5):
        assert client.post('/api/auth/login', json={'workshop': 'uno', 'email': 'u2@example.com', 'password': 'wrong'}).status_code == 401
    assert client.post('/api/auth/login', json={'workshop': 'uno', 'email': 'u2@example.com', 'password': 'Clave123'}).status_code == 401
    headers = signin(client)
    assert client.put('/api/roles/client/permissions', headers=headers, json={'permissions': ['users.write']}).status_code == 422
    assert client.put('/api/roles/client/permissions', headers=headers, json={'permissions': ['orders.own']}).status_code == 200

def test_deactivation_and_foreign_session(client):
    client_headers = signin(client, 2)
    session = client.get('/api/me/sessions', headers=client_headers).json()[0]
    admin_headers = signin(client)
    assert client.delete('/api/me/sessions/'+session['id'], headers=admin_headers).status_code == 404
    assert client.put('/api/users/2', headers=admin_headers, json={'name': 'Cliente', 'email': 'u2@example.com', 'role': 'client', 'active': False}).status_code == 200
    assert client.get('/api/me', headers=client_headers).status_code == 401
    assert client.get('/api/me', headers={'Authorization': 'Bearer altered.token.signature'}).status_code == 401

