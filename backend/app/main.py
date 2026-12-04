import secrets
import smtplib
import ssl
from contextlib import contextmanager
from email.message import EmailMessage
from math import ceil
from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import uuid4
import jwt
from cryptography.fernet import Fernet
from fastapi import APIRouter, FastAPI, Depends, HTTPException, Request, Response, BackgroundTasks
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, EmailStr, Field, ValidationError, ValidationInfo, field_validator
from sqlalchemy import delete, select, func, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session as DBSession
from starlette.datastructures import UploadFile
from .config import Settings, settings
from .database import db_session
from .models import Client, ClientEmailVerification, User, Workshop, Session, Reset, Audit, Grant, RateBucket, Role
from .models import AuthenticatorEnrollment, ClientEmailResend, LoginChallenge, PendingWorkshopRegistration, UserAuthenticator
from .authorization import permission_dependency
from .audit_session import AuditedSession
from .security import ROLES, PERMISSIONS, configurable_permissions, passwords, digest, validate_password
from .files import verified_photo, write_photo
from .management import WorkshopInput, ensure_workshop_unique, new_workshop, postal_catalog, workshop_location
from .role_service import ensure_base_roles, role_for, role_view
from .password_policy import Password
from .request_limits import RequestBodyLimit
from .validation import clean_name, normalize_name, normalize_rfc
from .validation_errors import safe_validation_errors
from .api_contract import TAGS, operation
from .swagger import install_openapi
from .totp import consume_code, decrypt_secret, matching_step
from .work_orders import can_read_work_orders, register_work_orders

api_router = APIRouter()


async def request_validation_failed(request, exception):
    return JSONResponse(status_code=422, content={'detail': safe_validation_errors(exception.errors())})


async def database_unavailable(request, exception):
    return JSONResponse(status_code=503, content={'detail': 'Servicio de datos temporalmente no disponible. Intenta de nuevo.'}, headers={'Retry-After': '30'})
DB = Annotated[DBSession, Depends(db_session)]
bearer = HTTPBearer(auto_error=False, scheme_name='BearerAuth',
                    description='JWT access_token devuelto por iniciar o renovar sesión.')
DOCS_COOKIE = '__Secure-taller-docs'
DOCS_AUDIENCE = 'm01-docs'
DOCS_PATHS = ('/docs', '/openapi.json')
def now(): return datetime.now(timezone.utc).replace(tzinfo=None)
def audit(db, action, user=None, target='', workshop_id=None):
    db.add(Audit(action=action, actor_id=user.id if user else None,
                 workshop_id=user.workshop_id if user else workshop_id, target=str(target)))
def rate_limit(db, request, scope, limit, *, subject=None, window_minutes=15):
    # El ámbito público usa la dirección de la conexión y el autenticado su propia clave.
    identity = subject if subject is not None else (request.client.host if request.client else 'unknown')
    key = digest(scope + ':' + identity)
    moment = now()
    expires_at = moment + timedelta(minutes=window_minutes)
    if db.scalar(select(RateBucket.key).where(RateBucket.key == key)) is None:
        db.add(RateBucket(key=key, hits=1, expires_at=expires_at))
        try: db.commit()
        except IntegrityError:
            db.rollback()
            return rate_limit(db, request, scope, limit, subject=subject, window_minutes=window_minutes)
        return
    bucket = db.scalar(select(RateBucket).where(RateBucket.key == key).with_for_update())
    moment = now()
    if bucket.expires_at <= moment:
        bucket.hits, bucket.expires_at = 0, moment + timedelta(minutes=window_minutes)
    blocked = bucket.hits >= limit
    if not blocked:
        bucket.hits += 1
    retry_after = max(1, ceil((bucket.expires_at - moment).total_seconds()))
    db.commit()
    if blocked:
        raise HTTPException(429, 'Demasiados intentos. Intenta más tarde.',
                            headers={'Retry-After': str(retry_after)})


def limit_auth_ip(request, db, scope):
    config = request.app.state.config
    rate_limit(db, request, scope, config.auth_ip_max_requests, window_minutes=config.auth_ip_window_minutes)
def view(user, workshop_status=None):
    data = dict(id=user.id, name=user.name, email=user.email, role=user.role_code, role_id=user.role, role_name=user.role_info.name, active=user.active, workshop_id=user.workshop_id)
    if workshop_status is not None:
        data['workshop_status'] = workshop_status
    return data


def session_view(db, user, workshop_status):
    return {**view(user, workshop_status),
            'work_orders': workshop_status == 'activo' and can_read_work_orders(db, user)}


def pending_email(db, user):
    pending = db.get(ClientEmailVerification, user.id)
    return pending is not None and not pending.used


def account_enabled(db, user):
    if (not user.active or user.role_code == 'system' or user.role_info.status != 'activo'
            or user.role_info.workshop_id != user.workshop_id or pending_email(db, user)):
        return False
    if user.role_code == 'client':
        inactive = db.scalar(select(Client.id).where(
            Client.workshop_id == user.workshop_id, Client.user_id == user.id, Client.status != 'activo',
        ))
        return inactive is None
    return True


def session_current(request: Request, db: DB, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    return authenticated_session(request, db, credentials.credentials if credentials else '', 'm01-spa')


def authenticated_session(request, db, access, audience):
    try:
        claims = jwt.decode(access, settings.jwt_secret.get_secret_value(), algorithms=['HS256'],
                            audience=audience, issuer='m01-api', options={'require': ['exp', 'sub', 'sid', 'aud', 'iss']})
        session = db.get(Session, claims['sid'])
        user = db.get(User, int(claims['sub']))
        if not session or not session.totp_verified or session.revoked or session.expires_at <= now() or not user or session.user_id != user.id or not account_enabled(db, user):
            raise ValueError()
        workshop = db.get(Workshop, user.workshop_id)
        if not workshop:
            raise ValueError()
        request.state.session_id = session.id
        request.state.actor_id = user.id
        request.state.workshop_id = user.workshop_id
        request.state.workshop_status = workshop.status
        return user
    except (jwt.PyJWTError, ValueError, TypeError, KeyError): raise HTTPException(401, 'Sesión inválida o vencida')


def docs_admin(request: Request, db: DB):
    user = authenticated_session(request, db, request.cookies.get(DOCS_COOKIE, ''), DOCS_AUDIENCE)
    if user.role_code != 'admin' or request.state.workshop_status != 'activo':
        raise HTTPException(403, 'Swagger requiere una sesión de Administrador de un taller activo')


SessionCurrent = Annotated[User, Depends(session_current)]


def current(request: Request, user: SessionCurrent):
    if request.state.workshop_status != 'activo':
        raise HTTPException(403, 'Taller inactivo')
    return user


Current = Annotated[User, Depends(current)]
permit_admin = permission_dependency(db_session, current, audit_admin_denials=True)
UsersRead = permit_admin('users.read')
UsersWrite = permit_admin('users.write')
RolesManage = permit_admin('roles.manage')


def scoped(db, user, user_id):
    target = db.scalar(select(User).where(User.id == user_id, User.workshop_id == user.workshop_id).with_for_update().execution_options(populate_existing=True))
    if not target: raise HTTPException(404, 'Usuario no encontrado')
    return target
def revoke_all(db, user):
    db.execute(update(Session).where(Session.user_id == user.id).values(revoked=True))
def token(user, session, audience='m01-spa'):
    return jwt.encode({'sub': str(user.id), 'sid': session.id, 'exp': now()+timedelta(minutes=10),
                       'iss': 'm01-api', 'aud': audience}, settings.jwt_secret.get_secret_value(), algorithm='HS256')
def cookies(request, response, refresh, csrf):
    secure = request.app.state.config.cookie_secure
    response.set_cookie('refresh', refresh, httponly=True, secure=secure, samesite='strict', path='/api/auth', max_age=604800)
    response.set_cookie('csrf', csrf, httponly=False, secure=secure, samesite='strict', path='/', max_age=604800)
def clear_docs_cookie(response):
    for path in DOCS_PATHS:
        response.delete_cookie(DOCS_COOKIE, path=path, secure=True, httponly=True, samesite='strict')


def sync_docs_cookie(request, response, user, session, workshop):
    config = request.app.state.config
    if config.app_env != 'production' or not config.enable_docs:
        return
    if user.role_code != 'admin' or workshop.status != 'activo':
        clear_docs_cookie(response)
        return
    credential = token(user, session, DOCS_AUDIENCE)
    for path in DOCS_PATHS:
        response.set_cookie(DOCS_COOKIE, credential, secure=True, httponly=True,
                            samesite='strict', max_age=600, path=path)


def trusted_csrf_origin(request):
    config = request.app.state.config
    origin = request.headers.get('origin')
    if origin in config.cors_origins:
        return True
    if config.app_env == 'development':
        return (request.url.hostname in ('localhost', '127.0.0.1')
                and origin == f'{request.url.scheme}://{request.url.netloc}')
    return config.enable_docs and origin == config.web_origin


def refresh_session(request, db):
    if not trusted_csrf_origin(request): raise HTTPException(403, 'Origen inválido')
    refresh = request.cookies.get('refresh', '')
    session = db.scalar(select(Session).where(Session.refresh_hash == digest(refresh)).with_for_update())
    csrf = request.headers.get('x-csrf-token', '')
    if not session or not session.totp_verified or session.revoked or session.expires_at <= now(): raise HTTPException(401, 'Sesión vencida')
    if not csrf or not secrets.compare_digest(session.csrf_hash, digest(csrf)): raise HTTPException(403, 'CSRF inválido')
    return session

class Login(BaseModel):
    model_config = ConfigDict(extra='forbid')
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class LoginChallengeInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    challenge: str = Field(pattern=r'^[A-Za-z0-9_-]{43}$')


class VerifyLogin(LoginChallengeInput):
    code: str = Field(pattern=r'^[0-9]{6}$')
    workshop_choice: str | None = Field(default=None, pattern=r'^[A-Za-z0-9_-]{16}$')


class EnrollmentToken(BaseModel):
    token: str = Field(pattern=r'^[A-Za-z0-9_-]{43}$')


class EnrollmentConfirmation(EnrollmentToken):
    code: str = Field(pattern=r'^[0-9]{6}$')


class RegistrationPassword(BaseModel):
    model_config = ConfigDict(extra='forbid')
    password: Password
    password_confirmation: str = Field(max_length=128)

    @field_validator('password_confirmation')
    @classmethod
    def matching_password(cls, value, info: ValidationInfo):
        if 'password' in info.data and value != info.data['password']:
            raise ValueError('Las contraseñas no coinciden')
        return value


class ClientRegistration(RegistrationPassword):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    workshop_rfc: str = Field(max_length=32)

    @field_validator('name', mode='before')
    @classmethod
    def tidy_name(cls, value):
        return clean_name(value) if isinstance(value, str) else value

    @field_validator('workshop_rfc')
    @classmethod
    def valid_rfc(cls, value):
        return normalize_rfc(value)


class ConfirmEmail(RegistrationPassword):
    token: str = Field(min_length=20, max_length=200)


class WorkshopRegistration(WorkshopInput, RegistrationPassword):
    account_name: str = Field(min_length=2, max_length=120)
    account_email: EmailStr

    @field_validator('account_name', mode='before')
    @classmethod
    def tidy_account_name(cls, value):
        return clean_name(value) if isinstance(value, str) else value


class PasswordInput(BaseModel):
    current_password: str = Field(max_length=128)
    password: Password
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
    password: Password
class EditUser(UserInput):
    password: Password | None = None
class GrantsInput(BaseModel):
    permissions: list[str]

REGISTRATION_FAILURE = 'No fue posible crear la cuenta. Revisa tus datos e intenta de nuevo.'
REGISTRATION_COOKIE = 'registration_csrf'
REGISTRATION_PATH = '/api/auth/register'
VERIFICATION_RESEND_COOLDOWN = timedelta(minutes=2)
VERIFICATION_LIFETIME = timedelta(minutes=20)


@api_router.get('/api/auth/register/csrf', **operation('registration_csrf'))
def registration_csrf(request: Request, response: Response):
    value = secrets.token_urlsafe(32)
    response.headers['Cache-Control'] = 'no-store'
    response.set_cookie(REGISTRATION_COOKIE, value, httponly=True, secure=request.app.state.config.cookie_secure,
                        samesite='strict', path=REGISTRATION_PATH, max_age=900)
    return {'csrf_token': value}


def reject_registration(db: DBSession, status_code: int = 400, detail=REGISTRATION_FAILURE):
    audit(db, 'client.registration.rejected')
    db.commit()
    raise HTTPException(status_code, detail)


def verify_registration_csrf(request: Request):
    cookie = request.cookies.get(REGISTRATION_COOKIE, '')
    header = request.headers.get('x-csrf-token', '')
    if (not trusted_csrf_origin(request) or not cookie
            or not secrets.compare_digest(digest(cookie), digest(header))):
        raise HTTPException(403, REGISTRATION_FAILURE)


def protect_registration(request: Request, db: DB):
    try:
        rate_limit(db, request, 'client-registration', 10)
        verify_registration_csrf(request)
    except HTTPException as error:
        reject_registration(db, error.status_code, error.detail)


def protect_workshop_registration(request: Request, db: DB):
    rate_limit(db, request, 'workshop-registration', 10)
    verify_registration_csrf(request)


@api_router.get(REGISTRATION_PATH + '/postal/{code}', **operation('registration_postal'))
def registration_postal(code: str, request: Request, db: DB):
    rate_limit(db, request, 'registration-postal', 120)
    return postal_catalog(db, code)


async def workshop_registration_form(request: Request, _: Annotated[None, Depends(protect_workshop_registration)]):
    if not request.headers.get('content-type', '').startswith('multipart/form-data'):
        raise HTTPException(422, 'Envía los datos del taller en el formulario de registro')
    try:
        form = await request.form(max_files=1, max_fields=16)
    except HTTPException as error:
        raise HTTPException(422, 'El formulario de registro no es válido') from error
    try:
        if len(form) != len(form.multi_items()):
            raise HTTPException(422, 'El formulario contiene campos repetidos')
        yield dict(form)
    finally:
        await form.close()


@contextmanager
def workshop_registration_session(db: DBSession):
    engine = db.get_bind()
    if engine.dialect.name != 'mysql':
        yield db
        return
    # Serializa el alta pública para comprobar el correo entre talleres y
    # reservar los identificadores de roles cuando se registra el primer taller.
    key = digest('workshop-registration:' + engine.url.database)
    with engine.connect() as conn:
        acquired = conn.scalar(text('SELECT GET_LOCK(:key, 5)'), {'key': key})
        if acquired != 1:
            raise HTTPException(503, 'No fue posible completar el registro. Intenta de nuevo.')
        try:
            conn.commit()
            with AuditedSession(bind=conn, expire_on_commit=False, info={
                'correlation_id': db.info.get('correlation_id') or uuid4().hex,
            }) as signup_db:
                yield signup_db
        finally:
            conn.execute(text('SELECT RELEASE_LOCK(:key)'), {'key': key})


def check_workshop_registration(db: DBSession, data: WorkshopInput, email: str):
    workshop_location(db, data)
    ensure_workshop_unique(db, data, include_rfc=True, report_fields=True)
    if db.scalar(select(User.id).where(User.email == email).limit(1)) is not None:
        raise HTTPException(409, 'Ya existe una cuenta con ese correo electrónico')


def reserve_workshop_registration(db: DBSession, data: WorkshopRegistration, photo):
    moment = now()
    expired = list(db.scalars(select(PendingWorkshopRegistration).where(
        PendingWorkshopRegistration.expires_at <= moment)))
    if expired:
        filenames = [item.filename for item in expired if item.filename]
        for item in expired:
            db.delete(item)
        db.commit()
        for filename in filenames:
            (settings.upload_dir / filename).unlink(missing_ok=True)

    email = str(data.account_email).lower()
    check_workshop_registration(db, data, email)
    details = {
        'RFC': PendingWorkshopRegistration.rfc == data.rfc,
        'nombre': PendingWorkshopRegistration.normalized_name == normalize_name(data.name),
        'correo de contacto': PendingWorkshopRegistration.contact_email == str(data.email).lower(),
        'correo electrónico': PendingWorkshopRegistration.account_email == email,
    }
    for label, condition in details.items():
        if db.scalar(select(PendingWorkshopRegistration.token_hash).where(condition)) is not None:
            raise HTTPException(409, f'Hay un registro pendiente con ese dato: {label}')

    content, filename = None, None
    if photo is not None:
        content, extension = verified_photo(photo)
        filename = uuid4().hex + extension
    secret = secrets.token_urlsafe(48)
    pending = PendingWorkshopRegistration(
        token_hash=digest(secret), expires_at=moment + VERIFICATION_LIFETIME,
        rfc=data.rfc, normalized_name=normalize_name(data.name), contact_email=str(data.email).lower(),
        account_email=email, account_name=data.account_name, filename=filename,
        workshop_data=data.model_dump(mode='json', include=set(WorkshopInput.model_fields)),
    )
    target = None
    try:
        db.add(pending)
        db.flush()
        if filename:
            target = write_photo(settings.upload_dir, filename, content)
        db.commit()
    except Exception:
        db.rollback()
        if target:
            target.unlink(missing_ok=True)
        raise
    return email, secret


def activate_workshop_registration(db: DBSession, pending: PendingWorkshopRegistration, password: str):
    data = WorkshopInput.model_validate(pending.workshop_data)
    check_workshop_registration(db, data, pending.account_email)
    workshop = new_workshop(data, pending.filename)
    try:
        db.add(workshop)
        db.flush()
        roles = ensure_base_roles(db, workshop.id)
        admin_user = User(workshop_id=workshop.id, name=pending.account_name, email=pending.account_email,
                          role=roles['admin'].id, password_hash=passwords.hash(password))
        db.add(admin_user)
        db.flush()
        workshop.created_by = admin_user.id
        audit(db, 'workshop.created', admin_user, target=workshop.id)
        audit(db, 'workshop.registration.created', admin_user, target=admin_user.id)
        db.delete(pending)
        db.commit()
    except Exception as error:
        db.rollback()
        if isinstance(error, IntegrityError):
            ensure_workshop_unique(db, data, include_rfc=True, report_fields=True)
        raise
    return {'message': 'Correo confirmado. Solicita a un operador la vinculación de tu autenticador.',
            'email': admin_user.email, 'workshop_rfc': workshop.rfc}


@api_router.post(REGISTRATION_PATH + '/workshop', status_code=201, **operation('register_workshop', WorkshopRegistration, multipart=True, photo=True))
def register_workshop(response: Response, db: DB, tasks: BackgroundTasks,
                      form: Annotated[dict, Depends(workshop_registration_form)]):
    photo = form.pop('photo', None)
    if photo is not None and not isinstance(photo, UploadFile):
        raise HTTPException(422, 'La foto debe ser un archivo JPG o PNG')
    try:
        data = WorkshopRegistration.model_validate(form)
    except ValidationError as error:
        fields = {item['loc'][0]: item['msg']
                  for item in safe_validation_errors(error.errors())
                  if item['loc'][0] in WorkshopRegistration.model_fields}
        raise HTTPException(422, {'message': 'Revisa los datos del registro', 'fields': fields})
    with workshop_registration_session(db) as signup_db:
        email, secret = reserve_workshop_registration(signup_db, data, photo)
    tasks.add_task(mail_workshop_verification, email, secret)
    response.delete_cookie(REGISTRATION_COOKIE, path=REGISTRATION_PATH)
    return {'message': 'Revisa tu correo para confirmar tu cuenta y activar tu taller.'}


@api_router.post('/api/auth/confirm-workshop-email', **operation('confirm_workshop_email'))
def confirm_workshop_email(data: ConfirmEmail, request: Request, db: DB):
    rate_limit(db, request, 'workshop-email-verification', 20)
    with workshop_registration_session(db) as signup_db:
        pending = signup_db.get(PendingWorkshopRegistration, digest(data.token), with_for_update=True)
        if not pending or pending.expires_at <= now():
            raise HTTPException(400, 'Enlace inválido o vencido')
        return activate_workshop_registration(signup_db, pending, data.password)


async def registration_payload(request: Request, _: Annotated[None, Depends(protect_registration)]):
    try:
        return await request.json()
    except ValueError:
        return None


@api_router.post(REGISTRATION_PATH, status_code=201, **operation('register_client', ClientRegistration))
def register_client(response: Response, db: DB, tasks: BackgroundTasks,
                    payload: Annotated[object, Depends(registration_payload)]):
    try:
        data = ClientRegistration.model_validate(payload)
    except ValidationError as error:
        fields = {
            item['loc'][0]: item['msg']
            for item in safe_validation_errors(error.errors())
            if item['loc'] and item['loc'][0] in ClientRegistration.model_fields
        }
        reject_registration(db, 422, {'message': REGISTRATION_FAILURE, 'fields': fields})

    email = str(data.email).lower()
    workshop = db.scalar(select(Workshop).where(Workshop.rfc == data.workshop_rfc).with_for_update())
    if not workshop or workshop.rfc != data.workshop_rfc or workshop.status != 'activo':
        reject_registration(db)
    candidates = db.scalars(select(Client).where(
        Client.workshop_id == workshop.id, func.lower(Client.email) == email
    ).with_for_update())
    matches = [item for item in candidates
               if item.email.lower() == email and normalize_name(item.name) == normalize_name(data.name)]
    if len(matches) != 1 or matches[0].status != 'activo' or matches[0].user_id is not None:
        reject_registration(db)
    customer = matches[0]
    role = db.scalar(select(Role).where(Role.workshop_id == workshop.id,
        Role.system_code == 'client', Role.status == 'activo').with_for_update())
    if not role:
        reject_registration(db)
    user = db.scalar(select(User).where(User.workshop_id == workshop.id, User.email == email).with_for_update())
    pending = db.get(ClientEmailVerification, user.id) if user else None
    if user and (not pending or pending.used or pending.client_id != customer.id
                 or pending.email != email or user.role != role.id):
        reject_registration(db)
    moment = now()
    try:
        if user is None:
            user = User(workshop_id=workshop.id, name=customer.name, email=email, role=role.id,
                        password_hash=passwords.hash(secrets.token_urlsafe(48)), active=False)
            db.add(user)
            db.flush()
            audit(db, 'client.registration.created', user, target=customer.id)
        latest = db.scalar(select(func.max(ClientEmailResend.expires_at)).where(
            ClientEmailResend.user_id == user.id)) if pending else None
        if pending is None or (latest or pending.expires_at) <= moment + VERIFICATION_LIFETIME - VERIFICATION_RESEND_COOLDOWN:
            secret = secrets.token_urlsafe(48)
            expires_at = moment + VERIFICATION_LIFETIME
            if pending is None:
                pending = ClientEmailVerification(user_id=user.id, workshop_id=workshop.id,
                                                  client_id=customer.id, email=email,
                                                  token_hash=digest(secret), expires_at=expires_at)
                db.add(pending)
            else:
                db.execute(delete(ClientEmailResend).where(
                    ClientEmailResend.user_id == user.id, ClientEmailResend.expires_at <= moment))
                db.add(ClientEmailResend(user_id=user.id, token_hash=digest(secret), expires_at=expires_at))
            tasks.add_task(mail_client_verification, email, secret)
        db.commit()
    except IntegrityError:
        db.rollback()
        reject_registration(db)
    response.delete_cookie(REGISTRATION_COOKIE, path=REGISTRATION_PATH)
    return {'message': 'Revisa tu correo para confirmar tu cuenta y establecer tu contraseña.'}


@api_router.post('/api/auth/confirm-client-email', **operation('confirm_client_email'))
def confirm_client_email(data: ConfirmEmail, request: Request, db: DB):
    rate_limit(db, request, 'client-email-verification', 20)
    token_hash = digest(data.token)
    verification_ids = select(ClientEmailVerification.user_id, ClientEmailVerification.workshop_id)
    identity = db.execute(verification_ids.where(ClientEmailVerification.token_hash == token_hash).union_all(
        verification_ids.join(ClientEmailResend, ClientEmailVerification.user_id == ClientEmailResend.user_id)
        .where(ClientEmailResend.token_hash == token_hash)
    )).one_or_none()
    if identity is None:
        raise HTTPException(400, 'Enlace inválido o vencido')
    user_id, workshop_id = identity
    workshop = db.scalar(select(Workshop).where(Workshop.id == workshop_id).with_for_update()) if workshop_id else None
    pending = db.get(ClientEmailVerification, user_id, with_for_update=True)
    invalid = 'Enlace inválido o vencido'
    if not workshop or workshop.status != 'activo' or not pending or pending.used:
        raise HTTPException(400, invalid)
    link = pending if pending.token_hash == token_hash else db.get(ClientEmailResend, token_hash, with_for_update=True)
    if not link or link.expires_at <= now():
        raise HTTPException(400, invalid)
    user = db.scalar(select(User).where(User.id == pending.user_id, User.workshop_id == workshop.id).with_for_update())
    customer = db.scalar(select(Client).where(
        Client.id == pending.client_id, Client.workshop_id == workshop.id).with_for_update())
    if (not user or user.email != pending.email or user.role_code != 'client' or user.role_info.status != 'activo'
            or user.role_info.workshop_id != workshop.id or not customer or customer.status != 'activo'
            or customer.user_id is not None or customer.email.lower() != pending.email):
        raise HTTPException(400, invalid)
    user.password_hash = passwords.hash(data.password)
    user.active, user.failures, user.locked_until = True, 0, None
    customer.user_id = user.id
    pending.used = True
    audit(db, 'client.registration.email_verified', user, target=customer.id)
    db.commit()
    return {'message': 'Correo confirmado. Solicita a un operador la vinculación de tu autenticador.', 'email': user.email, 'workshop_rfc': workshop.rfc}


LOGIN_FAILURE = 'Credenciales inválidas o cuenta no disponible'
LOGIN_CHALLENGE_SECONDS = 180
DUMMY_PASSWORD_HASH = passwords.hash(secrets.token_urlsafe(24))


def login_eligible(db, user, workshop):
    return (user is not None and workshop is not None and account_enabled(db, user)
            and (workshop.status == 'activo' or user.role_code == 'admin'))


def login_locked(user, moment):
    if user.locked_until and user.locked_until <= moment:
        user.failures, user.locked_until = 0, None
    return user.locked_until is not None


def fail_login(db, user, config, moment):
    user.failures += 1
    if user.failures >= config.auth_max_failures:
        user.locked_until = moment + timedelta(minutes=config.auth_lock_minutes)
        audit(db, 'login.locked', user)
    audit(db, 'login.failed', user)


def prune_login_challenges(db, moment):
    expired = list(db.scalars(select(LoginChallenge.token_hash).where(
        LoginChallenge.expires_at <= moment,
    ).order_by(LoginChallenge.expires_at).limit(100)))
    if expired:
        db.execute(delete(LoginChallenge).where(LoginChallenge.token_hash.in_(expired)))
        db.commit()


@api_router.post('/api/auth/login', **operation('login'))
def login(data: Login, request: Request, response: Response, db: DB):
    limit_auth_ip(request, db, 'login')
    config = request.app.state.config
    moment = now()
    prune_login_challenges(db, moment)
    email = str(data.email).lower()
    users = [user for user in db.scalars(select(User).where(User.email == email).order_by(User.id).with_for_update())
             if user.email.lower() == email]
    matches, eligible, options, choices = [], [], [], {}
    if not users:
        passwords.verify(data.password, DUMMY_PASSWORD_HASH)
    for user in users:
        verified = passwords.verify(data.password, user.password_hash)
        if verified:
            matches.append(user)
        workshop = db.get(Workshop, user.workshop_id)
        if not login_eligible(db, user, workshop) or login_locked(user, moment):
            continue
        eligible.append(user)
        if verified:
            choice = secrets.token_urlsafe(12)
            choices[choice] = {'user_id': user.id, 'workshop_id': user.workshop_id,
                               'password_fingerprint': digest(user.password_hash)}
            options.append({'id': choice, 'name': workshop.name, 'rfc': workshop.rfc})
    if not choices:
        if eligible and not matches:
            for user in eligible:
                fail_login(db, user, config, moment)
        else:
            audit(db, 'login.failed', users[0] if len(users) == 1 else None)
        db.commit()
        raise HTTPException(401, LOGIN_FAILURE)
    challenge = secrets.token_urlsafe(32)
    db.add(LoginChallenge(token_hash=digest(challenge), accounts=choices,
                          expires_at=now() + timedelta(seconds=LOGIN_CHALLENGE_SECONDS)))
    db.commit()
    response.headers['Cache-Control'] = 'no-store'
    return {'challenge': challenge, 'expires_in': LOGIN_CHALLENGE_SECONDS, 'workshops': options}


@api_router.post('/api/auth/login/verify', **operation('verify_login'))
def verify_login(data: VerifyLogin, request: Request, response: Response, db: DB):
    limit_auth_ip(request, db, 'login')
    config = request.app.state.config
    token_hash = digest(data.challenge)
    challenge = db.scalar(select(LoginChallenge).where(LoginChallenge.token_hash == token_hash).with_for_update())
    if not challenge or challenge.expires_at <= now():
        raise HTTPException(401, LOGIN_FAILURE)
    choice = data.workshop_choice
    if choice is None and len(challenge.accounts) == 1:
        choice = next(iter(challenge.accounts))
    account = challenge.accounts.get(choice)
    if not account:
        raise HTTPException(401, LOGIN_FAILURE)
    user = db.scalar(select(User).where(User.id == account['user_id'],
                                         User.workshop_id == account['workshop_id']).with_for_update())
    workshop = db.get(Workshop, account['workshop_id'])
    moment = now()
    if (challenge.expires_at <= moment or not login_eligible(db, user, workshop) or login_locked(user, moment)
            or not secrets.compare_digest(digest(user.password_hash), account['password_fingerprint'])):
        audit(db, 'login.failed', user)
        db.commit()
        raise HTTPException(401, LOGIN_FAILURE)
    if not consume_code(db, totp_cipher(config), user.id, data.code, moment):
        fail_login(db, user, config, moment)
        db.commit()
        raise HTTPException(401, LOGIN_FAILURE)
    consumed = db.execute(delete(LoginChallenge).where(LoginChallenge.token_hash == token_hash))
    if consumed.rowcount != 1:
        raise HTTPException(401, LOGIN_FAILURE)
    user.failures, user.locked_until = 0, None
    refresh, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
    lifetime = timedelta(days=7) if workshop.status == 'activo' else timedelta(minutes=10)
    session = Session(id=secrets.token_hex(32), user_id=user.id, refresh_hash=digest(refresh), csrf_hash=digest(csrf),
                      expires_at=moment+lifetime, agent=request.headers.get('user-agent', '')[:255], totp_verified=True)
    db.add(session); audit(db, 'login.success', user); db.commit()
    cookies(request, response, refresh, csrf)
    sync_docs_cookie(request, response, user, session, workshop)
    return {'access_token': token(user, session), 'user': session_view(db, user, workshop.status)}


@api_router.post('/api/auth/login/cancel', status_code=204, **operation('cancel_login'))
def cancel_login(data: LoginChallengeInput, db: DB):
    db.execute(delete(LoginChallenge).where(LoginChallenge.token_hash == digest(data.challenge)))
    db.commit()


def totp_cipher(config: Settings) -> Fernet:
    key = config.totp_encryption_key
    if key:
        try:
            return Fernet(key.get_secret_value().encode('ascii'))
        except ValueError:
            pass
    raise HTTPException(503, 'El servicio de autenticación no está disponible')


def enrollment_secret(data: EnrollmentToken, request: Request, db: DBSession):
    limit_auth_ip(request, db, 'totp-enrollment')
    cipher = totp_cipher(request.app.state.config)
    token_hash = digest(data.token)
    user_id = db.scalar(select(AuthenticatorEnrollment.user_id).where(
        AuthenticatorEnrollment.token_hash == token_hash,
    ))
    if user_id is not None:
        user = db.scalar(select(User).where(User.id == user_id).with_for_update())
        enrollment = db.scalar(select(AuthenticatorEnrollment).where(
            AuthenticatorEnrollment.user_id == user_id,
            AuthenticatorEnrollment.token_hash == token_hash,
        ).with_for_update())
        if enrollment and enrollment.expires_at > now() and user and account_enabled(db, user):
            workshop = db.get(Workshop, user.workshop_id)
            if workshop and (workshop.status == 'activo' or user.role_code == 'admin'):
                secret = decrypt_secret(cipher, user.id, enrollment.encrypted_secret)
                if secret is not None:
                    return user, enrollment, secret
    raise HTTPException(401, 'Autorización de configuración inválida o vencida')


@api_router.post('/api/auth/totp/setup', **operation('totp_setup'))
def setup_totp(data: EnrollmentToken, request: Request, response: Response, db: DB):
    _, enrollment, secret = enrollment_secret(data, request, db)
    if enrollment.revealed:
        raise HTTPException(401, 'La clave ya se mostró. Si no la conservas, solicita otra autorización')
    enrollment.revealed = True
    db.commit()
    response.headers['Cache-Control'] = 'no-store'
    return {'secret': secret}


@api_router.post('/api/auth/totp/confirm', status_code=204, **operation('totp_confirm'))
def confirm_totp(data: EnrollmentConfirmation, request: Request, db: DB):
    user, enrollment, secret = enrollment_secret(data, request, db)
    if not enrollment.revealed:
        raise HTTPException(401, 'Primero obtén la clave de configuración')
    step = matching_step(secret, data.code, now())
    if step is None:
        raise HTTPException(401, 'Código del autenticador inválido o vencido')
    credential = db.get(UserAuthenticator, user.id)
    if credential is None:
        credential = UserAuthenticator(user_id=user.id)
        db.add(credential)
    credential.encrypted_secret = enrollment.encrypted_secret
    credential.last_accepted_step = step
    revoke_all(db, user)
    db.delete(enrollment)
    audit(db, 'totp.enrollment.confirmed', user)
    db.commit()

@api_router.post('/api/auth/refresh', **operation('refresh'))
def refresh(request: Request, response: Response, db: DB):
    session = refresh_session(request, db)
    user = db.get(User, session.user_id)
    workshop = db.get(Workshop, user.workshop_id) if user else None
    if not user or not workshop or workshop.status != 'activo' or not account_enabled(db, user):
        raise HTTPException(401, 'Cuenta no disponible')
    secret, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
    session.refresh_hash, session.csrf_hash = digest(secret), digest(csrf)
    audit(db, 'session.refreshed', user); db.commit(); cookies(request, response, secret, csrf)
    sync_docs_cookie(request, response, user, session, workshop)
    return {'access_token': token(user, session), 'user': session_view(db, user, workshop.status)}

@api_router.post('/api/auth/logout', status_code=204, **operation('logout'))
def logout(request: Request, response: Response, db: DB):
    session = refresh_session(request, db)
    session.revoked = True; audit(db, 'session.logout', db.get(User, session.user_id)); db.commit()
    response.delete_cookie('refresh', path='/api/auth'); response.delete_cookie('csrf', path='/')
    if request.app.state.config.enable_docs:
        clear_docs_cookie(response)

def send_auth_mail(email, subject, content):
    message = EmailMessage(); message['From'] = settings.mail_from; message['To'] = email
    message['Subject'] = subject
    message.set_content(content)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        if settings.smtp_starttls:
            smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_user: smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
        smtp.send_message(message)


def mail_client_verification(email, secret):
    send_auth_mail(email, 'Confirma tu cuenta · Taller',
                   f'Confirma tu correo en 20 minutos: {settings.web_origin}/confirmar-correo#token={secret}')


def mail_workshop_verification(email, secret):
    send_auth_mail(email, 'Confirma tu taller · Taller',
                   f'Confirma tu correo en 20 minutos: {settings.web_origin}/confirmar-correo-taller#token={secret}')


@api_router.get('/api/me', **operation('me'))
def me(request: Request, user: SessionCurrent, db: DB):
    permissions = db.scalars(select(Grant.permission).where(
        Grant.workshop_id == user.workshop_id, Grant.role == user.role,
        Grant.permission.in_(configurable_permissions(user.role_code)),
    )).all()
    audit(db, 'profile.read', user); db.commit()
    return {**session_view(db, user, request.state.workshop_status), 'permissions': permissions}
@api_router.put('/api/me/password', status_code=204, **operation('change_password'))
def change_password(data: PasswordInput, user: Current, db: DB):
    validate_password(data.password)
    user = db.scalar(select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True))
    if not passwords.verify(data.current_password, user.password_hash): raise HTTPException(400, 'Contraseña actual incorrecta')
    user.password_hash = passwords.hash(data.password); revoke_all(db, user)
    db.execute(update(Reset).where(Reset.user_id == user.id).values(used=True))
    audit(db, 'password.changed', user); db.commit()
@api_router.get('/api/me/sessions', **operation('sessions'))
def sessions(request: Request, user: SessionCurrent, db: DB):
    query = select(Session).where(Session.user_id == user.id, Session.revoked.is_(False), Session.expires_at > now())
    if request.state.workshop_status != 'activo':
        query = query.where(Session.id == request.state.session_id)
    items = db.scalars(query).all()
    audit(db, 'sessions.read', user); db.commit()
    return [{'id': x.id, 'agent': x.agent, 'created_at': x.created_at, 'expires_at': x.expires_at, 'current': x.id == request.state.session_id} for x in items]
@api_router.delete('/api/me/sessions/{session_id}', status_code=204, **operation('close_session'))
def close_session(session_id: str, request: Request, user: SessionCurrent, db: DB):
    if request.state.workshop_status != 'activo' and session_id != request.state.session_id:
        raise HTTPException(404, 'Sesión no encontrada')
    item = db.scalar(select(Session).where(Session.id == session_id, Session.user_id == user.id))
    if not item: raise HTTPException(404, 'Sesión no encontrada')
    item.revoked = True; audit(db, 'session.revoked', user, session_id); db.commit()

@api_router.get('/api/users', **operation('users'))
def users(user: UsersRead, db: DB, page: int = 1, size: int = 10, q: str = ''):
    if page < 1 or not 1 <= size <= 100 or len(q) > 120: raise HTTPException(422, 'Paginación o búsqueda inválida')
    filters = [User.workshop_id == user.workshop_id]
    if q: filters.append(User.name.contains(q, autoescape=True) | User.email.contains(q, autoescape=True))
    total = db.scalar(select(func.count()).select_from(User).where(*filters))
    items = db.scalars(select(User).where(*filters).order_by(User.id).offset((page-1)*size).limit(size)).all()
    audit(db, 'users.read', user); db.commit()
    return {'items': [view(x) for x in items], 'total': total}
@api_router.get('/api/users/{user_id}', **operation('get_user'))
def get_user(user_id: int, user: UsersRead, db: DB):
    item = scoped(db, user, user_id)
    audit(db, 'user.read', user, user_id); db.commit()
    return view(item)
def check_role(db, user, value):
    role = role_for(db, user.workshop_id, value)
    if role.system_code == 'system': raise HTTPException(422, 'Rol humano inválido')
    return role
@api_router.post('/api/users', status_code=201, **operation('create_user'))
def create_user(data: NewUser, user: UsersWrite, db: DB):
    role = check_role(db, user, data.role); validate_password(data.password)
    item = User(workshop_id=user.workshop_id, name=data.name.strip(), email=str(data.email).lower(), role=role.id,
                active=data.active, password_hash=passwords.hash(data.password))
    db.add(item)
    try:
        db.flush(); audit(db, 'user.created', user, item.id); db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409, 'Correo ya registrado en este taller')
    return view(item)
@api_router.put('/api/users/{user_id}', **operation('edit_user'))
def edit_user(user_id: int, data: EditUser, user: UsersWrite, db: DB):
    # Serialize administrator changes per workshop to preserve at least one active admin.
    db.scalar(select(Workshop).where(Workshop.id == user.workshop_id).with_for_update())
    role = check_role(db, user, data.role)
    item = scoped(db, user, user_id)
    if item.role_code == 'admin' and item.active and (role.system_code != 'admin' or not data.active):
        count = len(db.scalars(select(User.id).join(Role, User.role == Role.id).where(User.workshop_id == user.workshop_id, Role.system_code == 'admin', Role.status == 'activo', User.active == True).with_for_update()).all())
        if count <= 1: raise HTTPException(409, 'Debe existir al menos un administrador activo')
    item.role_info = role
    changed = item.role != role.id or item.active != data.active or item.email != str(data.email).lower() or data.password is not None
    if data.password is not None: item.password_hash = passwords.hash(data.password)
    item.name, item.email, item.role, item.active = data.name.strip(), str(data.email).lower(), role.id, data.active
    if changed: revoke_all(db, item)
    try: audit(db, 'user.updated', user, item.id); db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409, 'Correo ya registrado en este taller')
    return view(item)
@api_router.get('/api/roles', **operation('roles'))
def roles(user: RolesManage, db: DB):
    grants = db.scalars(select(Grant).where(Grant.workshop_id == user.workshop_id)).all()
    catalog = db.scalars(select(Role).where(Role.workshop_id == user.workshop_id).order_by(Role.name)).all()
    audit(db, 'roles.read', user); db.commit()
    items = []
    for role in catalog:
        allowed = [] if role.system_code == 'system' else configurable_permissions(role.system_code)
        items.append({
            **role_view(role, [g.permission for g in grants if g.role == role.id and g.permission in allowed]),
            'allowed_permissions': allowed,
        })
    return {'catalog': PERMISSIONS, 'roles': items}
@api_router.put('/api/roles/{role}/permissions', **operation('set_permissions'))
def set_permissions(role: str, data: GrantsInput, user: RolesManage, db: DB):
    resolved = check_role(db, user, role)
    role = resolved.id
    if resolved.system_code == 'admin': raise HTTPException(409, 'Los permisos del administrador son fijos')
    requested = set(data.permissions)
    allowed = set(configurable_permissions(resolved.system_code))
    if requested - allowed:
        raise HTTPException(422, 'Uno o más permisos no están disponibles para este rol')
    db.scalar(select(Workshop).where(Workshop.id == user.workshop_id).with_for_update())
    existing = {grant.permission: grant for grant in db.scalars(select(Grant).where(
        Grant.workshop_id == user.workshop_id, Grant.role == role, Grant.permission.in_(allowed)
    ).with_for_update())}
    for permission in existing.keys() - requested:
        db.delete(existing[permission])
    for permission in requested - existing.keys():
        db.add(Grant(workshop_id=user.workshop_id, role=role, permission=permission))
    audit(db, 'role.updated', user, role); db.commit()
    return {'message': 'Permisos actualizados'}

async def headers(request, call_next):
    request.state.correlation_id = uuid4().hex
    response = await call_next(request)
    response.headers['X-Request-ID'] = request.state.correlation_id
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Referrer-Policy'] = 'no-referrer'
    if request.app.state.config.app_env == 'production':
        response.headers.setdefault('Content-Security-Policy', (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' blob: data:; font-src 'self' data:; "
            "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        ))
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Strict-Transport-Security'] = 'max-age=31536000'
    return response

@api_router.get('/api/health', **operation('health'))
def health():
    return {'status': 'ok'}


from .management import register_management
register_management(api_router, db_session, current, session_current)

from .m02 import register_m02
register_m02(api_router, db_session, current, rate_limit)
from .vehicle_cases import register_vehicle_cases
register_vehicle_cases(api_router, db_session, current, rate_limit)
register_work_orders(api_router, db_session, current)


def create_api(config: Settings):
    development = config.app_env == 'development'
    app = FastAPI(
        title='Taller · API de gestión',
        description=(
            'API de identidad y gestión de talleres, clientes y vehículos. Los datos se limitan al taller autorizado. '
            'Para probar operaciones con sesión, ejecuta el login y pega el access_token en Authorize (BearerAuth). '
            'Swagger usa las cookies del navegador y agrega X-CSRF-Token en registro, renovación y cierre de sesión.'
        ),
        version='1.0.0',
        contact={'name': 'Equipo de Taller / Gestión'},
        openapi_tags=TAGS,
        openapi_url=None, docs_url=None, redoc_url=None,
    )
    app.state.config = config
    app.include_router(api_router)
    app.add_middleware(RequestBodyLimit, config=config)
    app.add_middleware(CORSMiddleware, allow_origins=config.cors_origins, allow_credentials=True,
                       expose_headers=['Retry-After'],
                       allow_methods=['GET', 'POST', 'PUT', 'PATCH', 'DELETE'],
                       allow_headers=['Authorization', 'Content-Type', 'X-CSRF-Token'])
    app.middleware('http')(headers)
    app.add_exception_handler(RequestValidationError, request_validation_failed)
    app.add_exception_handler(SQLAlchemyError, database_unavailable)
    if development or config.enable_docs:
        install_openapi(app, development=development, authorization=[] if development else [Depends(docs_admin)])
    return app


app = create_api(settings)
