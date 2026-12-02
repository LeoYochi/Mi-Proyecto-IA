# Backend M01 · Archivos listos para ejecutar
Archivos implementados en el workspace. 12 pruebas aprobadas; MySQL real pendiente por ausencia de Docker. El .env local contiene secretos generados; se muestra únicamente .env.example.

## 1. Estructura de carpetas del backend

```text
backend/
  .env                 # Local, fuera del repositorio
  .env.example
  requirements.txt
  alembic.ini
  alembic/
    env.py
    script.py.mako
    versions/0001_m01.py
  app/
    __init__.py
    config.py
    database.py
    models.py
    security.py
    seed.py
    main.py
  tests/
    conftest.py
    test_database.py
    test_identity.py
docker-compose.yml
```

## 2. Archivo requirements.txt

### backend/requirements.txt

```text
fastapi>=0.115,<1
uvicorn[standard]>=0.30,<1
sqlalchemy>=2.0,<3
alembic>=1.13,<2
pymysql>=1.1,<2
cryptography>=43
pwdlib[argon2]>=0.2,<1
PyJWT>=2.9,<3
pydantic-settings>=2.5,<3
email-validator>=2.2,<3
pytest>=8,<10
httpx>=0.27,<1
```


## 3. Archivo .env.example

### backend/.env.example

```dotenv
DB_HOST=127.0.0.1
DB_PORT=3307
DB_USER=m01
DB_PASSWORD=CHANGE_ME_RANDOM_DB_PASSWORD
DB_NAME=taller
MYSQL_ROOT_PASSWORD=CHANGE_ME_RANDOM_ROOT_PASSWORD
JWT_SECRET=REPLACE_WITH_RANDOM_SECRET_AT_LEAST_32_CHARACTERS
CORS_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173"]
WEB_ORIGIN=http://localhost:5173
COOKIE_SECURE=false
SMTP_HOST=localhost
SMTP_PORT=1025
SMTP_USER=
SMTP_PASSWORD=
SMTP_STARTTLS=false
MAIL_FROM=identidad@taller.local
SEED_WORKSHOP_SLUG=taller-ejemplo
SEED_WORKSHOP_NAME=Taller de ejemplo
SEED_ADMIN_EMAIL=admin@example.com
SEED_ADMIN_PASSWORD=CHANGE_ME_RANDOM_ADMIN_PASSWORD
```


## 4. docker-compose.yml

### docker-compose.yml

```yaml
services:
  mysql:
    image: mysql:8.0
    restart: unless-stopped
    environment:
      MYSQL_DATABASE: ${DB_NAME:?Configura DB_NAME en backend/.env}
      MYSQL_USER: ${DB_USER:?Configura DB_USER en backend/.env}
      MYSQL_PASSWORD: ${DB_PASSWORD:?Configura DB_PASSWORD en backend/.env}
      MYSQL_ROOT_PASSWORD: ${MYSQL_ROOT_PASSWORD:?Configura MYSQL_ROOT_PASSWORD en backend/.env}
    ports:
      - "127.0.0.1:${DB_PORT:-3307}:3306"
    volumes:
      - mysql_data:/var/lib/mysql
    command: ["--character-set-server=utf8mb4", "--collation-server=utf8mb4_unicode_ci"]
    healthcheck:
      test: ["CMD-SHELL", "MYSQL_PWD=\"$${MYSQL_ROOT_PASSWORD}\" mysqladmin ping -h 127.0.0.1 -uroot --silent"]
      interval: 5s
      timeout: 5s
      retries: 30
      start_period: 30s

volumes:
  mysql_data:
```


## 5. Conexión y configuración

URL.create maneja contraseñas con caracteres especiales sin concatenar la URI. Referencia: [SQLAlchemy](https://docs.sqlalchemy.org/en/20/core/engines.html).
### backend/app/config.py

```python
from pathlib import Path
from pydantic import EmailStr, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    db_host: str = '127.0.0.1'
    db_port: int = Field(default=3307, ge=1, le=65535)
    db_user: str = 'm01'
    db_password: SecretStr
    db_name: str = Field(default='taller', pattern=r'^[A-Za-z0-9_]+$')
    jwt_secret: SecretStr
    cors_origins: list[str] = ['http://localhost:5173', 'http://127.0.0.1:5173']
    web_origin: str = 'http://localhost:5173'
    cookie_secure: bool = True
    smtp_host: str = 'localhost'
    smtp_port: int = 1025
    smtp_user: str = ''
    smtp_password: SecretStr = SecretStr('')
    smtp_starttls: bool = False
    mail_from: str = 'identidad@taller.local'
    seed_workshop_slug: str = 'taller-ejemplo'
    seed_workshop_name: str = 'Taller de ejemplo'
    seed_admin_email: EmailStr = 'admin@example.com'
    seed_admin_password: SecretStr | None = None
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / '.env',
        env_file_encoding='utf-8', extra='ignore')

    @field_validator('jwt_secret')
    @classmethod
    def strong_secret(cls, value):
        raw = value.get_secret_value()
        if len(raw) < 32 or raw.lower().startswith(('replace', 'change')):
            raise ValueError('JWT_SECRET requiere un secreto aleatorio de al menos 32 caracteres')
        return value

settings = Settings()
```

### backend/app/database.py

```python
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import sessionmaker
from fastapi import Request, HTTPException
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from .config import settings
from .models import Audit

# URL.create conserva correctamente caracteres especiales en la contraseña.
database_url = URL.create(
    'mysql+pymysql', username=settings.db_user,
    password=settings.db_password.get_secret_value(),
    host=settings.db_host, port=settings.db_port, database=settings.db_name,
    query={'charset': 'utf8mb4'})
engine = create_engine(database_url, pool_pre_ping=True, pool_recycle=1800,
                       connect_args={'connect_timeout': 10}, echo=False)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

def db_session(request: Request):
    with SessionLocal() as db:
        try:
            yield db
        except (HTTPException, RequestValidationError) as error:
            db.rollback()
            # Registrar también acciones rechazadas sin incluir cuerpo ni secretos.
            try:
                db.add(Audit(actor_id=getattr(request.state, 'actor_id', None),
                             workshop_id=getattr(request.state, 'workshop_id', None),
                             action=f'http.rejected.{getattr(error, "status_code", 422)}',
                             target=f'{request.method} {request.url.path}'[:120]))
                db.commit()
            except SQLAlchemyError:
                db.rollback()
            raise
        except Exception:
            db.rollback()
            raise
        # Cada operación confirma explícitamente su transacción.
        # El context manager revierte lo pendiente y cierra la sesión.
```


## 6. Modelos SQLAlchemy

### backend/app/models.py

```python
from datetime import datetime, timezone
from sqlalchemy import String, ForeignKey, DateTime, Boolean, Integer, UniqueConstraint, MetaData
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

def utcnow(): return datetime.now(timezone.utc).replace(tzinfo=None)
class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        'ix': 'ix_%(table_name)s_%(column_0_name)s',
        'uq': 'uq_%(table_name)s_%(column_0_name)s',
        'fk': 'fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s',
        'pk': 'pk_%(table_name)s'})

class Role(Base):
    __tablename__ = 'roles'
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)

class Workshop(Base):
    __tablename__ = 'workshops'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(64), unique=True)

class User(Base):
    __tablename__ = 'users'
    __table_args__ = (UniqueConstraint('workshop_id', 'email', name='uq_users_workshop_email'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    workshop_id: Mapped[int] = mapped_column(ForeignKey('workshops.id'), index=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254))
    role: Mapped[str] = mapped_column(ForeignKey('roles.id'))
    password_hash: Mapped[str] = mapped_column(String(255))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    failures: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

class Session(Base):
    __tablename__ = 'sessions'
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    refresh_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    agent: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class Reset(Base):
    __tablename__ = 'password_resets'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used: Mapped[bool] = mapped_column(Boolean, default=False)

class Grant(Base):
    __tablename__ = 'role_permissions'
    workshop_id: Mapped[int] = mapped_column(ForeignKey('workshops.id'), primary_key=True)
    role: Mapped[str] = mapped_column(ForeignKey('roles.id'), primary_key=True)
    permission: Mapped[str] = mapped_column(String(64), primary_key=True)

class Audit(Base):
    __tablename__ = 'audit_events'
    id: Mapped[int] = mapped_column(primary_key=True)
    workshop_id: Mapped[int | None] = mapped_column(ForeignKey('workshops.id'), nullable=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    action: Mapped[str] = mapped_column(String(64))
    target: Mapped[str] = mapped_column(String(120), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class RateBucket(Base):
    __tablename__ = 'rate_buckets'
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    hits: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
```


## 7. Configuración de Alembic y migración inicial

Esquema administrado únicamente con Alembic; no create_all en ejecución ni seed. Inicial para base vacía. Referencia: [Alembic](https://alembic.sqlalchemy.org/en/latest/tutorial.html).
### backend/alembic.ini

```ini
[alembic]
script_location = %(here)s/alembic
prepend_sys_path = %(here)s
path_separator = os

[loggers]
keys = root,sqlalchemy,alembic
[handlers]
keys = console
[formatters]
keys = generic
[logger_root]
level = WARN
handlers = console
qualname =
[logger_sqlalchemy]
level = WARN
handlers =
qualname = sqlalchemy.engine
[logger_alembic]
level = INFO
handlers =
qualname = alembic
[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic
[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
datefmt = %H:%M:%S
```

### backend/alembic/env.py

```python
from logging.config import fileConfig
from alembic import context
from app.database import engine, database_url
from app.models import Base

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)
target_metadata = Base.metadata

def offline():
    context.configure(url=database_url, target_metadata=target_metadata,
                      literal_binds=True, dialect_opts={'paramstyle': 'named'},
                      compare_type=True)
    with context.begin_transaction(): context.run_migrations()

def online():
    # connection permite pruebas de migración sin cambiar la URL productiva.
    connection = config.attributes.get('connection')
    if connection is not None:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction(): context.run_migrations()
    else:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
            with context.begin_transaction(): context.run_migrations()

if context.is_offline_mode(): offline()
else: online()
```

### backend/alembic/script.py.mako

```mako
"""${message}"""
from alembic import op
import sqlalchemy as sa
${imports if imports else ""}
revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}
branch_labels = ${repr(branch_labels)}
depends_on = ${repr(depends_on)}

def upgrade():
    ${upgrades if upgrades else "pass"}

def downgrade():
    ${downgrades if downgrades else "pass"}
```

### backend/alembic/versions/0001_m01.py

```python
"""Esquema inicial M01. Revisado y explícito; no depende de modelos futuros."""
from alembic import op
import sqlalchemy as sa

revision = '0001_m01'
down_revision = None
branch_labels = None
depends_on = None
MYSQL = {'mysql_engine': 'InnoDB', 'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}

def upgrade():
    op.create_table('roles',
        sa.Column('id', sa.String(32), nullable=False),
        sa.Column('name', sa.String(80), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_roles'),
        sa.UniqueConstraint('name', name='uq_roles_name'), **MYSQL)
    op.create_table('workshops',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('slug', sa.String(64), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_workshops'),
        sa.UniqueConstraint('slug', name='uq_workshops_slug'), **MYSQL)
    op.create_table('users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('workshop_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('email', sa.String(254), nullable=False),
        sa.Column('role', sa.String(32), nullable=False),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False),
        sa.Column('failures', sa.Integer(), nullable=False),
        sa.Column('locked_until', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['workshop_id'], ['workshops.id'], name='fk_users_workshop_id_workshops'),
        sa.ForeignKeyConstraint(['role'], ['roles.id'], name='fk_users_role_roles'),
        sa.PrimaryKeyConstraint('id', name='pk_users'),
        sa.UniqueConstraint('workshop_id', 'email', name='uq_users_workshop_email'), **MYSQL)
    op.create_index('ix_users_workshop_id', 'users', ['workshop_id'])
    op.create_table('sessions',
        sa.Column('id', sa.String(64), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('refresh_hash', sa.String(64), nullable=False),
        sa.Column('csrf_hash', sa.String(64), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('revoked', sa.Boolean(), nullable=False),
        sa.Column('agent', sa.String(255), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_sessions_user_id_users'),
        sa.PrimaryKeyConstraint('id', name='pk_sessions'),
        sa.UniqueConstraint('refresh_hash', name='uq_sessions_refresh_hash'), **MYSQL)
    op.create_index('ix_sessions_user_id', 'sessions', ['user_id'])
    op.create_table('password_resets',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('token_hash', sa.String(64), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('used', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_password_resets_user_id_users'),
        sa.PrimaryKeyConstraint('id', name='pk_password_resets'),
        sa.UniqueConstraint('token_hash', name='uq_password_resets_token_hash'), **MYSQL)
    op.create_index('ix_password_resets_user_id', 'password_resets', ['user_id'])
    op.create_table('role_permissions',
        sa.Column('workshop_id', sa.Integer(), nullable=False),
        sa.Column('role', sa.String(32), nullable=False),
        sa.Column('permission', sa.String(64), nullable=False),
        sa.ForeignKeyConstraint(['workshop_id'], ['workshops.id'], name='fk_role_permissions_workshop_id_workshops'),
        sa.ForeignKeyConstraint(['role'], ['roles.id'], name='fk_role_permissions_role_roles'),
        sa.PrimaryKeyConstraint('workshop_id', 'role', 'permission', name='pk_role_permissions'), **MYSQL)
    op.create_table('audit_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('workshop_id', sa.Integer(), nullable=True),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(64), nullable=False),
        sa.Column('target', sa.String(120), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['workshop_id'], ['workshops.id'], name='fk_audit_events_workshop_id_workshops'),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], name='fk_audit_events_actor_id_users'),
        sa.PrimaryKeyConstraint('id', name='pk_audit_events'), **MYSQL)
    op.create_table('rate_buckets',
        sa.Column('key', sa.String(64), nullable=False),
        sa.Column('hits', sa.Integer(), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('key', name='pk_rate_buckets'), **MYSQL)

def downgrade():
    for table in ['rate_buckets', 'audit_events', 'role_permissions', 'password_resets', 'sessions', 'users', 'workshops', 'roles']:
        op.drop_table(table)
```


## 8. Seed de roles y administrador

Ejecutar después de la migración. Repetirlo conserva credenciales y permisos existentes. Sistema se persiste, pero no inicia sesión humana.
### backend/app/seed.py

```python
"""python -m app.seed: idempotente; ejecutar después de alembic upgrade head."""
from sqlalchemy import select
from .config import settings
from .database import SessionLocal
from .models import Role, Workshop, User, Grant, Audit
from .security import ROLES, DEFAULTS, passwords, validate_password

def seed(db):
    if settings.seed_admin_password is None:
        raise ValueError('Configura SEED_ADMIN_PASSWORD en .env')
    password = settings.seed_admin_password.get_secret_value()
    validate_password(password)
    if password.lower().startswith(('change', 'replace')):
        raise ValueError('Reemplaza SEED_ADMIN_PASSWORD antes de ejecutar el seed')
    for role, name in ROLES.items():
        if db.get(Role, role) is None: db.add(Role(id=role, name=name))
    db.flush()
    workshop = db.scalar(select(Workshop).where(Workshop.slug == settings.seed_workshop_slug))
    if workshop is None:
        workshop = Workshop(slug=settings.seed_workshop_slug, name=settings.seed_workshop_name)
        db.add(workshop); db.flush()
        for role, permissions in DEFAULTS.items():
            for permission in permissions:
                db.add(Grant(workshop_id=workshop.id, role=role, permission=permission))
    email = str(settings.seed_admin_email).lower()
    admin = db.scalar(select(User).where(User.workshop_id == workshop.id, User.email == email))
    if admin is None:
        admin = User(workshop_id=workshop.id, name='Administrador inicial', email=email,
                     role='admin', password_hash=passwords.hash(password), active=True)
        db.add(admin); db.flush()
        db.add(Audit(workshop_id=workshop.id, actor_id=None, action='seed.admin.created', target=str(admin.id)))
    elif admin.role != 'admin' or not admin.active:
        raise ValueError('La cuenta existente no es administrador activo; el seed no la sobrescribe')
    # Repetir el seed no cambia contraseñas, permisos modificados ni usuarios existentes.
    return admin.id

def main():
    with SessionLocal.begin() as db: seed(db)
    print('Seed completado: seis roles y administrador del taller de ejemplo')

if __name__ == '__main__': main()
```


## 9. Endpoints de M01 con su código

### backend/app/security.py

```python
import hashlib
from pwdlib import PasswordHash
from fastapi import HTTPException

passwords = PasswordHash.recommended()
ROLES = {'admin': 'Administrador del taller', 'receptionist': 'Recepcionista', 'advisor': 'Asesor de servicio', 'technician': 'Técnico', 'client': 'Cliente', 'system': 'Sistema'}
PERMISSIONS = ['users.read', 'users.write', 'roles.manage', 'clients.read', 'clients.write', 'vehicles.read', 'vehicles.write', 'orders.open', 'orders.assigned', 'orders.own']
DEFAULTS = {
    'admin': PERMISSIONS,
    'receptionist': ['clients.read', 'clients.write', 'vehicles.read', 'vehicles.write', 'orders.open'],
    'advisor': ['clients.read', 'vehicles.read', 'orders.open'],
    'technician': ['orders.assigned'], 'client': ['orders.own'], 'system': []}
def digest(value): return hashlib.sha256(value.encode()).hexdigest()
def validate_password(value):
    if len(value) < 12 or len(value) > 128:
        raise HTTPException(422, 'La contraseña debe tener entre 12 y 128 caracteres')
    return value
```

### backend/app/main.py

```python
import secrets
import smtplib
from email.message import EmailMessage
from datetime import datetime, timedelta, timezone
from typing import Annotated
import jwt
from fastapi import FastAPI, Depends, HTTPException, Request, Response, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import select, func, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session as DBSession
from .config import settings
from .database import db_session
from .models import User, Workshop, Session, Reset, Audit, Grant, RateBucket, Role
from .security import ROLES, PERMISSIONS, passwords, digest, validate_password

app = FastAPI(title='M01 · Identidad del taller', version='1.0.0')
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                   allow_methods=['GET', 'POST', 'PUT', 'PATCH', 'DELETE'], allow_headers=['Authorization', 'Content-Type', 'X-CSRF-Token'])
@app.exception_handler(SQLAlchemyError)
async def database_unavailable(request, exception):
    return JSONResponse(status_code=503, content={'detail': 'Servicio de datos temporalmente no disponible. Intenta de nuevo.'}, headers={'Retry-After': '30'})
DB = Annotated[DBSession, Depends(db_session)]
bearer = HTTPBearer(auto_error=False)
def now(): return datetime.now(timezone.utc).replace(tzinfo=None)
def audit(db, action, user=None, target='', workshop_id=None):
    db.add(Audit(action=action, actor_id=user.id if user else None,
                 workshop_id=user.workshop_id if user else workshop_id, target=str(target)))
def rate_limit(db, request, scope, limit):
    # Persistent buckets work across API workers. Client IP comes from the trusted server connection.
    key = digest(scope + ':' + (request.client.host if request.client else 'unknown'))
    bucket = db.scalar(select(RateBucket).where(RateBucket.key == key).with_for_update())
    if not bucket:
        db.add(RateBucket(key=key, hits=1, expires_at=now()+timedelta(minutes=15)))
        try: db.commit()
        except IntegrityError:
            db.rollback()
            return rate_limit(db, request, scope, limit)
        return
    if bucket.expires_at <= now(): bucket.hits, bucket.expires_at = 0, now()+timedelta(minutes=15)
    bucket.hits += 1
    blocked = bucket.hits > limit
    db.commit()
    if blocked: raise HTTPException(429, 'Demasiados intentos. Intenta en 15 minutos')
def view(user):
    return dict(id=user.id, name=user.name, email=user.email, role=user.role, active=user.active, workshop_id=user.workshop_id)
def current(request: Request, db: DB, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    access = credentials.credentials if credentials else ''
    try:
        claims = jwt.decode(access, settings.jwt_secret.get_secret_value(), algorithms=['HS256'],
                            audience='m01-spa', issuer='m01-api', options={'require': ['exp', 'sub', 'sid', 'aud', 'iss']})
        session = db.get(Session, claims['sid'])
        user = db.get(User, int(claims['sub']))
        if not session or session.revoked or session.expires_at <= now() or not user or not user.active or user.role == 'system' or session.user_id != user.id:
            raise ValueError()
        request.state.session_id = session.id
        request.state.actor_id = user.id
        request.state.workshop_id = user.workshop_id
        return user
    except (jwt.PyJWTError, ValueError, TypeError, KeyError): raise HTTPException(401, 'Sesión inválida o vencida')
Current = Annotated[User, Depends(current)]
def admin(db, user):
    if user.role != 'admin':
        audit(db, 'access.denied', user); db.commit()
        raise HTTPException(403, 'Se requiere Administrador del taller')
def scoped(db, user, user_id):
    target = db.scalar(select(User).where(User.id == user_id, User.workshop_id == user.workshop_id).with_for_update().execution_options(populate_existing=True))
    if not target: raise HTTPException(404, 'Usuario no encontrado')
    return target
def revoke_all(db, user):
    db.execute(update(Session).where(Session.user_id == user.id).values(revoked=True))
def token(user, session):
    return jwt.encode({'sub': str(user.id), 'sid': session.id, 'exp': now()+timedelta(minutes=10),
                       'iss': 'm01-api', 'aud': 'm01-spa'}, settings.jwt_secret.get_secret_value(), algorithm='HS256')
def cookies(response, refresh, csrf):
    response.set_cookie('refresh', refresh, httponly=True, secure=settings.cookie_secure, samesite='strict', path='/api/auth', max_age=604800)
    response.set_cookie('csrf', csrf, httponly=False, secure=settings.cookie_secure, samesite='strict', path='/', max_age=604800)
def refresh_session(request, db):
    if request.headers.get('origin') not in settings.cors_origins: raise HTTPException(403, 'Origen inválido')
    refresh = request.cookies.get('refresh', '')
    session = db.scalar(select(Session).where(Session.refresh_hash == digest(refresh)).with_for_update())
    csrf = request.headers.get('x-csrf-token', '')
    if not session or session.revoked or session.expires_at <= now(): raise HTTPException(401, 'Sesión vencida')
    if not csrf or not secrets.compare_digest(session.csrf_hash, digest(csrf)): raise HTTPException(403, 'CSRF inválido')
    return session

class Login(BaseModel):
    workshop: str = Field(min_length=1, max_length=64)
    email: EmailStr
    password: str = Field(max_length=128)
class Recovery(BaseModel):
    workshop: str = Field(min_length=1, max_length=64)
    email: EmailStr
class ResetInput(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str
class PasswordInput(BaseModel):
    current_password: str = Field(max_length=128)
    password: str
class UserInput(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    role: str
    active: bool = True
    @field_validator('name')
    @classmethod
    def nonempty_name(cls, value):
        value = value.strip()
        if len(value) < 2: raise ValueError('El nombre requiere al menos dos caracteres')
        return value
class NewUser(UserInput):
    password: str
class GrantsInput(BaseModel):
    permissions: list[str]

DUMMY_HASH = passwords.hash(secrets.token_urlsafe(32))
@app.post('/api/auth/login')
def login(data: Login, request: Request, response: Response, db: DB):
    rate_limit(db, request, 'login', 30)
    workshop = db.scalar(select(Workshop).where(Workshop.slug == data.workshop))
    user = db.scalar(select(User).where(User.workshop_id == workshop.id, User.email == str(data.email).lower()).with_for_update()) if workshop else None
    valid = passwords.verify(data.password, user.password_hash if user else DUMMY_HASH)
    if not user or not valid or not user.active or user.role == 'system' or (user.locked_until and user.locked_until > now()):
        if user:
            user.failures += 1
            if user.failures >= 5: user.locked_until = now()+timedelta(minutes=15)
        audit(db, 'login.failed', user); db.commit()
        raise HTTPException(401, 'Credenciales inválidas o cuenta no disponible')
    user.failures, user.locked_until = 0, None
    refresh, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
    session = Session(id=secrets.token_hex(32), user_id=user.id, refresh_hash=digest(refresh), csrf_hash=digest(csrf),
                      expires_at=now()+timedelta(days=7), agent=request.headers.get('user-agent', '')[:255])
    db.add(session); audit(db, 'login.success', user); db.commit()
    cookies(response, refresh, csrf)
    return {'access_token': token(user, session), 'user': view(user)}

@app.post('/api/auth/refresh')
def refresh(request: Request, response: Response, db: DB):
    session = refresh_session(request, db)
    user = db.get(User, session.user_id)
    if not user.active or user.role == 'system': raise HTTPException(401, 'Cuenta no disponible')
    secret, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
    session.refresh_hash, session.csrf_hash = digest(secret), digest(csrf)
    audit(db, 'session.refreshed', user); db.commit(); cookies(response, secret, csrf)
    return {'access_token': token(user, session), 'user': view(user)}

@app.post('/api/auth/logout', status_code=204)
def logout(request: Request, response: Response, db: DB):
    session = refresh_session(request, db)
    session.revoked = True; audit(db, 'session.logout', db.get(User, session.user_id)); db.commit()
    response.delete_cookie('refresh', path='/api/auth'); response.delete_cookie('csrf', path='/')

def mail_reset(email, secret):
    message = EmailMessage(); message['From'] = settings.mail_from; message['To'] = email
    message['Subject'] = 'Restablecer contraseña · Taller'
    message.set_content(f'Restablece tu contraseña en 20 minutos: {settings.web_origin}/restablecer#token={secret}')
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        if settings.smtp_starttls: smtp.starttls()
        if settings.smtp_user: smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
        smtp.send_message(message)

@app.post('/api/auth/forgot-password', status_code=202)
def forgot(data: Recovery, request: Request, tasks: BackgroundTasks, db: DB):
    rate_limit(db, request, 'recovery', 10)
    workshop = db.scalar(select(Workshop).where(Workshop.slug == data.workshop))
    user = db.scalar(select(User).where(User.workshop_id == workshop.id, User.email == str(data.email).lower(), User.active == True).with_for_update()) if workshop else None
    if user and user.role != 'system':
        secret = secrets.token_urlsafe(48)
        db.execute(update(Reset).where(Reset.user_id == user.id).values(used=True))
        db.add(Reset(user_id=user.id, token_hash=digest(secret), expires_at=now()+timedelta(minutes=20)))
        tasks.add_task(mail_reset, user.email, secret)
    audit(db, 'password.requested', user); db.commit()
    return {'message': 'Si la cuenta está disponible, recibirás un enlace de recuperación.'}

@app.post('/api/auth/reset-password', status_code=204)
def reset(data: ResetInput, request: Request, db: DB):
    rate_limit(db, request, 'reset', 20); validate_password(data.password)
    item = db.scalar(select(Reset).where(Reset.token_hash == digest(data.token)).with_for_update())
    if not item or item.used or item.expires_at <= now(): raise HTTPException(400, 'Enlace inválido o vencido')
    user = db.scalar(select(User).where(User.id == item.user_id).with_for_update())
    if not user.active: raise HTTPException(400, 'Enlace inválido o vencido')
    user.password_hash = passwords.hash(data.password); user.failures = 0; user.locked_until = None
    db.execute(update(Reset).where(Reset.user_id == user.id).values(used=True))
    revoke_all(db, user); audit(db, 'password.reset', user); db.commit()

@app.get('/api/me')
def me(user: Current, db: DB):
    permissions = db.scalars(select(Grant.permission).where(Grant.workshop_id == user.workshop_id, Grant.role == user.role)).all()
    audit(db, 'profile.read', user); db.commit()
    return {**view(user), 'permissions': permissions}
@app.put('/api/me/password', status_code=204)
def change_password(data: PasswordInput, user: Current, db: DB):
    validate_password(data.password)
    user = db.scalar(select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True))
    if not passwords.verify(data.current_password, user.password_hash): raise HTTPException(400, 'Contraseña actual incorrecta')
    user.password_hash = passwords.hash(data.password); revoke_all(db, user)
    db.execute(update(Reset).where(Reset.user_id == user.id).values(used=True))
    audit(db, 'password.changed', user); db.commit()
@app.get('/api/me/sessions')
def sessions(request: Request, user: Current, db: DB):
    items = db.scalars(select(Session).where(Session.user_id == user.id, Session.revoked == False, Session.expires_at > now())).all()
    audit(db, 'sessions.read', user); db.commit()
    return [{'id': x.id, 'agent': x.agent, 'created_at': x.created_at, 'expires_at': x.expires_at, 'current': x.id == request.state.session_id} for x in items]
@app.delete('/api/me/sessions/{session_id}', status_code=204)
def close_session(session_id: str, user: Current, db: DB):
    item = db.scalar(select(Session).where(Session.id == session_id, Session.user_id == user.id))
    if not item: raise HTTPException(404, 'Sesión no encontrada')
    item.revoked = True; audit(db, 'session.revoked', user, session_id); db.commit()

@app.get('/api/users')
def users(user: Current, db: DB, page: int = 1, size: int = 10, q: str = ''):
    admin(db, user)
    if page < 1 or not 1 <= size <= 100 or len(q) > 120: raise HTTPException(422, 'Paginación o búsqueda inválida')
    filters = [User.workshop_id == user.workshop_id]
    if q: filters.append(User.name.contains(q, autoescape=True) | User.email.contains(q, autoescape=True))
    total = db.scalar(select(func.count()).select_from(User).where(*filters))
    items = db.scalars(select(User).where(*filters).order_by(User.id).offset((page-1)*size).limit(size)).all()
    audit(db, 'users.read', user); db.commit()
    return {'items': [view(x) for x in items], 'total': total}
@app.get('/api/users/{user_id}')
def get_user(user_id: int, user: Current, db: DB):
    admin(db, user)
    item = scoped(db, user, user_id)
    audit(db, 'user.read', user, user_id); db.commit()
    return view(item)
def check_role(role):
    if role not in ROLES or role == 'system': raise HTTPException(422, 'Rol humano inválido')
@app.post('/api/users', status_code=201)
def create_user(data: NewUser, user: Current, db: DB):
    admin(db, user); check_role(data.role); validate_password(data.password)
    item = User(workshop_id=user.workshop_id, name=data.name.strip(), email=str(data.email).lower(), role=data.role,
                active=data.active, password_hash=passwords.hash(data.password))
    db.add(item)
    try:
        db.flush(); audit(db, 'user.created', user, item.id); db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409, 'Correo ya registrado en este taller')
    return view(item)
@app.put('/api/users/{user_id}')
def edit_user(user_id: int, data: UserInput, user: Current, db: DB):
    admin(db, user); check_role(data.role)
    # Serialize administrator changes per workshop to preserve at least one active admin.
    db.scalar(select(Workshop).where(Workshop.id == user.workshop_id).with_for_update())
    item = scoped(db, user, user_id)
    if item.role == 'admin' and item.active and (data.role != 'admin' or not data.active):
        count = len(db.scalars(select(User.id).where(User.workshop_id == user.workshop_id, User.role == 'admin', User.active == True).with_for_update()).all())
        if count <= 1: raise HTTPException(409, 'Debe existir al menos un administrador activo')
    changed = item.role != data.role or item.active != data.active or item.email != str(data.email).lower()
    item.name, item.email, item.role, item.active = data.name.strip(), str(data.email).lower(), data.role, data.active
    if changed: revoke_all(db, item)
    try: audit(db, 'user.updated', user, item.id); db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409, 'Correo ya registrado en este taller')
    return view(item)
@app.get('/api/roles')
def roles(user: Current, db: DB):
    admin(db, user)
    grants = db.scalars(select(Grant).where(Grant.workshop_id == user.workshop_id)).all()
    catalog = db.scalars(select(Role).order_by(Role.id)).all()
    audit(db, 'roles.read', user); db.commit()
    return {'catalog': PERMISSIONS, 'roles': [{'id': role.id, 'name': role.name, 'permissions': [g.permission for g in grants if g.role == role.id]} for role in catalog]}
@app.put('/api/roles/{role}/permissions')
def set_permissions(role: str, data: GrantsInput, user: Current, db: DB):
    admin(db, user); check_role(role)
    if role == 'admin': raise HTTPException(409, 'Los permisos del administrador son fijos')
    if set(data.permissions) - set(PERMISSIONS) or any(p.startswith(('users.', 'roles.')) for p in data.permissions):
        raise HTTPException(422, 'La administración de identidad es exclusiva del administrador')
    db.scalar(select(Workshop).where(Workshop.id == user.workshop_id).with_for_update())
    for grant in db.scalars(select(Grant).where(Grant.workshop_id == user.workshop_id, Grant.role == role).with_for_update()).all(): db.delete(grant)
    db.flush()
    for permission in set(data.permissions): db.add(Grant(workshop_id=user.workshop_id, role=role, permission=permission))
    audit(db, 'role.updated', user, role); db.commit()
    return {'message': 'Permisos actualizados'}

@app.middleware('http')
async def headers(request, call_next):
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response
```


## 10. Comandos para levantar todo paso a paso

Desde la raíz, en PowerShell. Requiere Docker/Compose con motor activo y Python 3.11+. El .env ya existe en este workspace; no sobrescribirlo. Al copiar el ejemplo en otra máquina, reemplazar los cuatro secretos antes de continuar.

```powershell
if (-not (Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }
# Generar secretos y editar el archivo si se copió el ejemplo:
# python -c "import secrets; print(secrets.token_urlsafe(48))"
docker compose --env-file backend/.env up -d --wait mysql
docker compose --env-file backend/.env ps
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m pytest -q
$env:RUN_MYSQL_TESTS='1'
.\.venv\Scripts\python.exe -m pytest -q tests/test_database.py
Remove-Item Env:RUN_MYSQL_TESTS
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

API: http://127.0.0.1:8000/docs. Login: clave taller-ejemplo, correo admin@example.com y contraseña SEED_ADMIN_PASSWORD del .env local. La API corre en el host; MySQL se publica en 127.0.0.1:3307 y conserva datos en mysql_data. No ejecutar docs/mysql.sql adicionalmente a Alembic. Si hay una base antigua sin Alembic, necesita revisar su esquema antes de aplicar esta inicial.

SMTP_HOST/PORT/USER/PASSWORD y STARTTLS requieren configuración del proveedor para enviar recuperación. COOKIE_SECURE=false solo para HTTP local. En HTTPS: true. No se implementó ningún módulo fuera de M01.

## 11. Pruebas mínimas con pytest

### backend/tests/conftest.py

```python
import os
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
from app.models import Base, User, Workshop, Grant, Role
from app.database import db_session
from app.main import app
from app.security import passwords, DEFAULTS, ROLES

@pytest.fixture
def client(monkeypatch):
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        db.add_all([Role(id=key, name=value) for key, value in ROLES.items()]); db.flush()
        db.add_all([Workshop(id=1, slug='uno', name='Uno'), Workshop(id=2, slug='dos', name='Dos')]); db.flush()
        for uid, wid, role in [(1, 1, 'admin'), (2, 1, 'client'), (3, 2, 'admin')]:
            db.add(User(id=uid, workshop_id=wid, name=f'Persona {uid}', email=f'u{uid}@example.com', role=role, password_hash=passwords.hash('ClaveSegura123!')))
        for wid in [1, 2]:
            for role, perms in DEFAULTS.items():
                for p in perms: db.add(Grant(workshop_id=wid, role=role, permission=p))
        db.commit()
    monkeypatch.setattr(database, 'SessionLocal', factory)
    def override(request: Request = None):
        yield from db_session(request)
    app.dependency_overrides[db_session] = override
    with TestClient(app) as c: yield c
    app.dependency_overrides.clear(); engine.dispose()

def signin(client, uid=1, workshop='uno'):
    r = client.post('/api/auth/login', json={'workshop': workshop, 'email': f'u{uid}@example.com', 'password': 'ClaveSegura123!'})
    assert r.status_code == 200
    return {'Authorization': 'Bearer '+r.json()['access_token']}
```

### backend/tests/test_database.py

```python
import os
import pytest
from sqlalchemy import text, select, func, inspect
from alembic import command
from alembic.config import Config
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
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
    response = client.post('/api/auth/login', json={'workshop': 'uno', 'email': 'u2@example.com', 'password': 'ClaveSegura123!'})
    headers = {'Authorization': 'Bearer '+response.json()['access_token']}
    assert client.get('/api/users', headers=headers).status_code == 403
    generator = app.dependency_overrides[db_session]()
    db = next(generator)
    assert db.scalar(select(Audit).where(Audit.action == 'http.rejected.403', Audit.actor_id == 2, Audit.workshop_id == 1)) is not None
    generator.close()
    response = client.post('/api/auth/login', json={'workshop': 'uno', 'email': 'u1@example.com', 'password': 'ClaveSegura123!'})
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
        assert len(inspect(connection).get_table_names()) == 9  # 8 tablas + alembic_version
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    monkeypatch.setattr(settings, 'seed_admin_password', SecretStr('SeedPasswordSegura123!'))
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
        assert connection.scalar(text('SELECT version_num FROM alembic_version')) == '0001_m01'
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
```

### backend/tests/test_identity.py

```python
from datetime import timedelta
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from app.security import passwords, digest, validate_password
from app.models import Reset, User
from app.database import db_session
from app.main import app, now
from conftest import signin

def test_password_hash_and_policy():
    hashed = passwords.hash('ClaveSegura123!')
    assert hashed.startswith('$argon2id$')
    assert passwords.verify('ClaveSegura123!', hashed)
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
    payload = {'name': 'Nuevo técnico', 'email': 'nuevo@example.com', 'role': 'technician', 'password': 'ClaveSegura123!'}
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
    assert client.put('/api/me/password', headers=headers, json={'current_password': 'incorrecta', 'password': 'OtraClaveSegura123!'}).status_code == 400
    assert client.put('/api/me/password', headers=headers, json={'current_password': 'ClaveSegura123!', 'password': 'OtraClaveSegura123!'}).status_code == 204
    assert client.get('/api/me', headers=headers).status_code == 401

def test_single_use_reset_and_generic_recovery(client):
    headers = signin(client)
    generator = app.dependency_overrides[db_session]()
    db = next(generator)
    db.add(Reset(user_id=1, token_hash=digest('secret-token-with-enough-length'), expires_at=now()+timedelta(minutes=20))); db.commit(); generator.close()
    payload = {'token': 'secret-token-with-enough-length', 'password': 'OtraClaveSegura123!'}
    assert client.post('/api/auth/reset-password', json=payload).status_code == 204
    assert client.post('/api/auth/reset-password', json=payload).status_code == 400
    assert client.get('/api/me', headers=headers).status_code == 401
    assert client.post('/api/auth/forgot-password', json={'workshop': 'uno', 'email': 'missing@example.com'}).status_code == 202

def test_lockout_and_permission_restrictions(client):
    for _ in range(5):
        assert client.post('/api/auth/login', json={'workshop': 'uno', 'email': 'u2@example.com', 'password': 'wrong'}).status_code == 401
    assert client.post('/api/auth/login', json={'workshop': 'uno', 'email': 'u2@example.com', 'password': 'ClaveSegura123!'}).status_code == 401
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
```

Resultado: 12 aprobadas, 1 omitida. La omitida atraviesa PyMySQL/MySQL real y verifica SELECT 1, versión 8, revisión Alembic, seis roles, login, perfil y logout. Activarla con RUN_MYSQL_TESTS=1 después de levantar MySQL, migrar y ejecutar seed. Docker no está instalado en este entorno; esa verificación permanece pendiente.

