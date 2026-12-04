import os
from datetime import timezone
from pathlib import Path
if not (Path(__file__).resolve().parents[1] / '.env').exists():
    os.environ.setdefault('DB_PASSWORD', 'test-password')
os.environ['JWT_SECRET'] = 'test-secret-0123456789-abcdefghijklmnopqrstuvwxyz'
os.environ['COOKIE_SECURE'] = 'false'
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from fastapi import Request
from app import database
from app.audit_session import AuditedSession
from app.models import Base, User, Workshop, Grant, Role
from app.database import db_session
from app.main import app
from app.security import passwords, DEFAULTS, ROLES
from cryptography.fernet import Fernet
from pydantic import SecretStr
from app.config import settings

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, 'totp_encryption_key', SecretStr(Fernet.generate_key().decode('ascii')))
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, class_=AuditedSession, expire_on_commit=False)
    with factory() as db:
        db.add_all([Workshop(id=1, slug='uno', name='Uno'), Workshop(id=2, slug='dos', name='Dos')]); db.flush()
        from app.role_service import ensure_base_roles
        catalogs = {wid: ensure_base_roles(db, wid) for wid in [1, 2]}
        for uid, wid, role in [(1, 1, 'admin'), (2, 1, 'client'), (3, 2, 'admin')]:
            db.add(User(id=uid, workshop_id=wid, name=f'Persona {uid}', email=f'u{uid}@example.com', role=catalogs[wid][role].id, password_hash=passwords.hash('Clave123')))
        db.commit()
    monkeypatch.setattr(database, 'SessionLocal', factory)
    def override(request: Request = None):
        yield from db_session(request)
    app.dependency_overrides[db_session] = override
    with TestClient(app) as c: yield c
    app.dependency_overrides.clear(); engine.dispose()

def signin(client, uid=1, workshop='uno'):
    r = authenticate(client, f'u{uid}@example.com', provision_code(uid))
    assert r.status_code == 200
    return {'Authorization': 'Bearer '+r.json()['access_token']}


def authenticate(client, email, code, password='Clave123'):
    result = client.post('/api/auth/login', json={'email': email, 'password': password})
    if result.status_code != 200:
        return result
    return client.post('/api/auth/login/verify', json={'challenge': result.json()['challenge'], 'code': code})


def provision_code(user_id):
    """Provision a fresh credential for suites focused on post-login behavior."""
    import pyotp
    from app.main import now, totp_cipher
    from app.models import UserAuthenticator
    from app.totp import encrypt_secret, generate_secret

    secret = generate_secret()
    with database.SessionLocal.begin() as db:
        db.merge(UserAuthenticator(user_id=user_id, encrypted_secret=encrypt_secret(totp_cipher(settings), user_id, secret),
                                   last_accepted_step=-1))
    return pyotp.TOTP(secret).at(now().replace(tzinfo=timezone.utc))
