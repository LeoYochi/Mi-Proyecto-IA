import os
import pytest
from sqlalchemy import text, select, func, inspect
from alembic import command
from alembic.config import Config
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from app.config import settings
from app.database import engine, database_url, db_session
from app.models import Base, Role, User, Audit
from app.main import app
from app.seed import seed

def test_mysql_driver_configuration():
    assert database_url.drivername == 'mysql+pymysql'
    assert database_url.host == settings.db_host
    assert database_url.port == settings.db_port
    assert database_url.database == settings.db_name
    assert database_url.query['charset'] == 'utf8mb4'

def test_isolated_connection(client):
    generator = app.dependency_overrides[db_session]()
    db = next(generator)
    assert db.scalar(text('SELECT 1')) == 1
    generator.close()

def test_reads_and_rejected_actions_are_audited(client):
    response = client.post('/api/auth/login', json={'workshop': 'uno', 'email': 'u2@example.com', 'password': 'Clave123'})
    headers = {'Authorization': 'Bearer '+response.json()['access_token']}
    assert client.get('/api/users', headers=headers).status_code == 403
    generator = app.dependency_overrides[db_session]()
    db = next(generator)
    assert db.scalar(select(Audit).where(Audit.action == 'http.rejected.403', Audit.actor_id == 2, Audit.workshop_id == 1)) is not None
    generator.close()
    response = client.post('/api/auth/login', json={'workshop': 'uno', 'email': 'u1@example.com', 'password': 'Clave123'})
    assert response.status_code == 200
    headers = {'Authorization': 'Bearer '+response.json()['access_token']}
    assert client.get('/api/me', headers=headers).status_code == 200
    assert client.get('/api/users', headers=headers).status_code == 200
    generator = app.dependency_overrides[db_session]()
    db = next(generator)
    actions = set(db.scalars(select(Audit.action)).all())
    assert {'login.success', 'profile.read', 'users.read'} <= actions
    generator.close()

def test_migration_matches_models_and_seed(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from pydantic import SecretStr
    local_engine = create_engine('sqlite://')
    config = Config('alembic.ini')
    with local_engine.begin() as connection:
        config.attributes['connection'] = connection
        command.upgrade(config, 'head')
        assert set(inspect(connection).get_table_names()) == set(Base.metadata.tables) | {'alembic_version'}
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    monkeypatch.setattr(settings, 'seed_admin_password', SecretStr('Seed123!'))
    factory = sessionmaker(local_engine)
    with factory.begin() as db: first = seed(db)
    with factory.begin() as db:
        assert seed(db) == first
        assert db.scalar(select(func.count()).select_from(Role)) == 6
        assert db.scalar(select(func.count()).select_from(User)) == 1
        assert db.scalar(select(func.count()).select_from(Audit)) == 1
    with local_engine.begin() as connection:
        config.attributes['connection'] = connection
        command.downgrade(config, 'base')
        assert inspect(connection).get_table_names() == ['alembic_version']
    local_engine.dispose()

@pytest.mark.skipif(os.environ.get('RUN_MYSQL_TESTS') != '1', reason='Requiere MySQL migrado y seed; RUN_MYSQL_TESTS=1')
def test_real_mysql_connection_and_seed_login():
    from fastapi.testclient import TestClient
    with engine.connect() as connection:
        assert connection.scalar(text('SELECT 1')) == 1
        assert connection.scalar(text('SELECT VERSION()')).startswith('8.')
        head = ScriptDirectory.from_config(Config('alembic.ini')).get_current_head()
        assert connection.scalar(text('SELECT version_num FROM alembic_version')) == head
        assert connection.scalar(select(func.count()).select_from(Role)) == 6
    assert settings.seed_admin_password is not None
    # No override: atraviesa PyMySQL y MySQL real; no crea ni elimina tablas.
    with TestClient(app) as client:
        response = client.post('/api/auth/login', json={
            'workshop': settings.seed_workshop_slug,
            'email': str(settings.seed_admin_email),
            'password': settings.seed_admin_password.get_secret_value()})
        assert response.status_code == 200
        data = response.json()
        assert data['user']['role'] == 'admin'
        headers = {'Authorization': 'Bearer '+data['access_token']}
        assert client.get('/api/me', headers=headers).status_code == 200
        csrf = client.cookies['csrf']
        assert client.post('/api/auth/logout', headers={'Origin': settings.web_origin, 'X-CSRF-Token': csrf}).status_code == 204

