from .files import verified_photo, write_photo
from .authorization import permission_dependency
import io
import re
import uuid
import warnings
from pathlib import Path
from typing import Annotated, Literal
from PIL import Image, ImageOps, UnidentifiedImageError
from fastapi import Depends, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, EmailStr, Field, ValidationError, field_validator
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DBSession
from .config import settings
from .models import Role, User, Session, Workshop, Colony, Municipality, State, Audit
from .role_service import role_view, ensure_base_roles
from .validation import clean_name, normalize_name, normalize_rfc, POSTAL_PATTERN
from .api_contract import operation
from .validation_errors import safe_validation_errors

class RoleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    @field_validator('name')
    @classmethod
    def name_valid(cls, value):
        value = clean_name(value)
        if len(value) < 2: raise ValueError('Nombre de al menos dos caracteres')
        return value
    @field_validator('description')
    @classmethod
    def description_valid(cls, value): return value.strip() or None if value is not None else None

class RoleEdit(RoleCreate):
    status: Literal['activo', 'inactivo'] = 'activo'

class WorkshopInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=3, max_length=120)
    rfc: str
    email: EmailStr
    street_number: str = Field(min_length=3, max_length=180)
    postal_code: str = Field(pattern=POSTAL_PATTERN)
    state_id: str = Field(pattern=r'^[0-9]{2}$')
    municipality_id: int = Field(gt=0)
    colony_id: int = Field(gt=0)
    @field_validator('rfc')
    @classmethod
    def rfc_valid(cls, value): return normalize_rfc(value)
    @field_validator('name', 'street_number')
    @classmethod
    def text_valid(cls, value):
        value = clean_name(value)
        if len(value) < 3: raise ValueError('Campo de al menos tres caracteres')
        return value

def record(db, user, action, target=''):
    db.add(Audit(workshop_id=user.workshop_id, actor_id=user.id, action=action, target=str(target)))

def scoped_role(db, user, role_id):
    role = db.scalar(select(Role).where(Role.id == role_id, Role.workshop_id == user.workshop_id).with_for_update())
    if not role: raise HTTPException(404, 'Rol no encontrado')
    return role

def duplicate_role(db, user, name, exclude=None):
    query = select(Role.id).where(Role.workshop_id == user.workshop_id, Role.normalized_name == normalize_name(name))
    if exclude: query = query.where(Role.id != exclude)
    if db.scalar(query): raise HTTPException(409, 'Ya existe un rol con ese nombre, incluso si está inactivo')

def deactivate_role(db, user, role):
    if role.system_code == 'admin': raise HTTPException(409, 'El rol Administrador debe permanecer activo')
    role.status = 'inactivo'
    user_ids = select(User.id).where(User.workshop_id == user.workshop_id, User.role == role.id)
    db.execute(update(Session).where(Session.user_id.in_(user_ids)).values(revoked=True))


def workshop_scope(user):
    return or_(Workshop.id == user.workshop_id, Workshop.registered_by_workshop_id == user.workshop_id)


def workshop_location(db, data):
    row = db.execute(select(Colony, Municipality, State).join(
        Municipality, Colony.municipality_id == Municipality.id
    ).join(State, Municipality.state_id == State.id).where(Colony.id == data.colony_id)).first()
    if not row or row[0].postal_code != data.postal_code or row[1].id != data.municipality_id or row[2].id != data.state_id:
        raise HTTPException(422, 'Colonia, municipio, estado y código postal no corresponden')
    return row


def workshop_view(workshop, colony, municipality, state):
    return dict(id=workshop.id, name=workshop.name, rfc=workshop.rfc, email=workshop.email,
                street_number=workshop.street_number, codigo_postal=colony.postal_code if colony else None,
                state_id=state.id if state else None, municipality_id=municipality.id if municipality else None,
                colony_id=colony.id if colony else None, estado=state.name if state else None,
                municipio=municipality.name if municipality else None, colonia=colony.name if colony else None,
                status=workshop.status, photo_url=f'/api/talleres/{workshop.id}/foto' if workshop.photo_filename else None)


def workshop_row(db, workshop_id, user=None):
    query = select(Workshop, Colony, Municipality, State).outerjoin(
        Colony, Workshop.colony_id == Colony.id
    ).outerjoin(Municipality, Colony.municipality_id == Municipality.id).outerjoin(
        State, Municipality.state_id == State.id).where(Workshop.id == workshop_id)
    if user is not None: query = query.where(workshop_scope(user))
    return db.execute(query).first()


def scoped_workshop(db, user, workshop_id, lock=False):
    query = select(Workshop).where(Workshop.id == workshop_id, workshop_scope(user))
    if lock: query = query.with_for_update().execution_options(populate_existing=True)
    workshop = db.scalar(query)
    if not workshop: raise HTTPException(404, 'Taller no encontrado')
    return workshop


def ensure_workshop_unique(db, data, exclude_id=None, include_rfc=False, report_fields=False):
    checks = {
        'nombre': Workshop.normalized_name == normalize_name(data.name),
        'correo de contacto': Workshop.email == str(data.email).lower(),
    }
    if include_rfc:
        checks['RFC'] = Workshop.rfc == data.rfc
    conditions = or_(*checks.values())
    if report_fields:
        rows = db.execute(select(*checks.values()).where(conditions)).all()
        conflicts = [field for index, field in enumerate(checks) if any(row[index] for row in rows)]
        if conflicts:
            raise HTTPException(409, 'Ya existe un taller con estos datos: ' + ', '.join(conflicts))
        return
    query = select(Workshop.id).where(conditions)
    if exclude_id is not None: query = query.where(Workshop.id != exclude_id)
    if db.scalar(query):
        message = 'Ya existe un taller con ese RFC, nombre o email' if include_rfc else 'Ya existe un taller con ese nombre o email'
        raise HTTPException(409, message)

def postal_catalog(db, code):
    if not re.fullmatch(POSTAL_PATTERN, code):
        raise HTTPException(422, 'El código postal debe tener cinco dígitos')
    rows = db.execute(select(Colony, Municipality, State).join(
        Municipality, Colony.municipality_id == Municipality.id
    ).join(State, Municipality.state_id == State.id).where(
        Colony.postal_code == code
    ).order_by(Colony.name)).all()
    if not rows:
        raise HTTPException(404, 'Código postal no encontrado en el catálogo cargado')
    states = {s.id: dict(id=s.id, nombre=s.name) for _, _, s in rows}
    municipalities = {m.id: dict(id=m.id, nombre=m.name, estado_id=s.id) for _, m, s in rows}
    return dict(codigo_postal=code,
                estado=next(iter(states.values())) if len(states) == 1 else None,
                municipio=next(iter(municipalities.values())) if len(municipalities) == 1 else None,
                estados=list(states.values()), municipios=list(municipalities.values()),
                colonias=[dict(id=c.id, nombre=c.name, municipio_id=m.id, estado_id=s.id) for c, m, s in rows])


def new_workshop(data, filename, user=None):
    return Workshop(name=data.name, normalized_name=normalize_name(data.name), slug='taller-'+uuid.uuid4().hex,
                    rfc=data.rfc, email=str(data.email).lower(), street_number=data.street_number,
                    colony_id=data.colony_id, photo_filename=filename, created_by=user.id if user else None,
                    registered_by_workshop_id=user.workshop_id if user else None, status='activo')


def register_management(app, db_dependency, current_dependency, session_dependency):
    DB = Annotated[DBSession, Depends(db_dependency)]
    permit = permission_dependency(db_dependency, current_dependency)
    RoleManage = permit('roles.manage')
    WorkshopRead = permit('workshops.read')
    WorkshopWrite = permit('workshops.write')
    WorkshopReactivate = permission_dependency(db_dependency, session_dependency)('workshops.reactivate')

    @app.post('/api/roles', status_code=201, **operation('create_role'))
    def create_role(data: RoleCreate, user: RoleManage, db: DB):
        db.scalar(select(Workshop).where(Workshop.id == user.workshop_id).with_for_update())
        duplicate_role(db, user, data.name)
        role = Role(id=uuid.uuid4().hex, workshop_id=user.workshop_id, name=data.name,
                    normalized_name=normalize_name(data.name), description=data.description, status='activo')
        db.add(role)
        try:
            db.flush(); record(db, user, 'role.created', role.id); db.commit()
        except IntegrityError:
            db.rollback(); raise HTTPException(409, 'Ya existe un rol con ese nombre')
        return role_view(role)

    @app.get('/api/roles/{role_id}', **operation('read_role'))
    def get_role(role_id: str, user: RoleManage, db: DB):
        role = scoped_role(db, user, role_id)
        record(db, user, 'role.read', role.id); db.commit()
        return role_view(role)

    @app.put('/api/roles/{role_id}', **operation('update_role'))
    def edit_role(role_id: str, data: RoleEdit, user: RoleManage, db: DB):
        db.scalar(select(Workshop).where(Workshop.id == user.workshop_id).with_for_update())
        role = scoped_role(db, user, role_id)
        duplicate_role(db, user, data.name, role.id)
        if data.status == 'inactivo': deactivate_role(db, user, role)
        else: role.status = 'activo'
        role.name, role.normalized_name, role.description = data.name, normalize_name(data.name), data.description
        try:
            db.flush(); record(db, user, 'role.updated', role.id); db.commit()
        except IntegrityError:
            db.rollback(); raise HTTPException(409, 'Ya existe un rol con ese nombre')
        return role_view(role)

    @app.delete('/api/roles/{role_id}', **operation('delete_role'))
    def delete_role(role_id: str, user: RoleManage, db: DB):
        db.scalar(select(Workshop).where(Workshop.id == user.workshop_id).with_for_update())
        role = scoped_role(db, user, role_id)
        deactivate_role(db, user, role)
        record(db, user, 'role.deactivated', role.id); db.commit()
        return role_view(role)

    @app.get('/api/codigos-postales/{code}', **operation('postal_lookup'))
    def postal_lookup(code: str, user: WorkshopRead, db: DB):
        result = postal_catalog(db, code)
        record(db, user, 'postal.read', code); db.commit()
        return result

    @app.post('/api/talleres', status_code=201, **operation('create_workshop'))
    def create_workshop(user: WorkshopWrite, db: DB,
                        name: Annotated[str, Form()], rfc: Annotated[str, Form()], email: Annotated[str, Form()],
                        street_number: Annotated[str, Form()], postal_code: Annotated[str, Form()],
                        state_id: Annotated[str, Form()], municipality_id: Annotated[int, Form()], colony_id: Annotated[int, Form()],
                        photo: Annotated[UploadFile, File()]):
        try:
            data = WorkshopInput(name=name, rfc=rfc, email=email, street_number=street_number, postal_code=postal_code,
                                 state_id=state_id, municipality_id=municipality_id, colony_id=colony_id)
        except ValidationError as error:
            raise HTTPException(422, safe_validation_errors(error.errors()))
        colony = workshop_location(db, data)
        ensure_workshop_unique(db, data, include_rfc=True)
        content, extension = verified_photo(photo)
        filename = uuid.uuid4().hex + extension
        target = settings.upload_dir / filename
        workshop = new_workshop(data, filename, user)
        db.add(workshop)
        written = False
        try:
            db.flush()
            ensure_base_roles(db, workshop.id)
            record(db, user, 'workshop.created', workshop.id)
            db.flush()
            write_photo(settings.upload_dir, filename, content)
            written = True
            db.commit()
        except IntegrityError:
            db.rollback()
            if written: target.unlink(missing_ok=True)
            raise HTTPException(409, 'Ya existe un taller con ese RFC, nombre o email')
        except Exception:
            db.rollback()
            if written: target.unlink(missing_ok=True)
            raise
        return workshop_view(workshop, colony[0], colony[1], colony[2])

    @app.get('/api/talleres', **operation('list_workshops'))
    def list_workshops(user: WorkshopRead, db: DB):
        rows = db.execute(select(Workshop, Colony, Municipality, State).outerjoin(
            Colony, Workshop.colony_id == Colony.id
        ).outerjoin(Municipality, Colony.municipality_id == Municipality.id).outerjoin(
            State, Municipality.state_id == State.id).where(workshop_scope(user)).order_by(Workshop.id.desc())).all()
        record(db, user, 'workshops.read', 'list'); db.commit()
        return {'items': [workshop_view(*row) for row in rows]}

    @app.get('/api/talleres/{workshop_id}', **operation('read_workshop'))
    def get_workshop(workshop_id: int, user: WorkshopRead, db: DB):
        row = workshop_row(db, workshop_id, user)
        if not row: raise HTTPException(404, 'Taller no encontrado')
        record(db, user, 'workshop.read', workshop_id); db.commit()
        return workshop_view(*row)

    @app.put('/api/talleres/{workshop_id}', **operation('update_workshop'))
    def update_workshop(workshop_id: int, user: WorkshopWrite, db: DB,
                        name: Annotated[str, Form()], email: Annotated[str, Form()],
                        street_number: Annotated[str, Form()], postal_code: Annotated[str, Form()],
                        state_id: Annotated[str, Form()], municipality_id: Annotated[int, Form()], colony_id: Annotated[int, Form()],
                        photo: Annotated[UploadFile | None, File()] = None):
        workshop = scoped_workshop(db, user, workshop_id, lock=True)
        try:
            data = WorkshopInput(name=name, rfc=workshop.rfc, email=email, street_number=street_number,
                                 postal_code=postal_code, state_id=state_id, municipality_id=municipality_id, colony_id=colony_id)
        except ValidationError as error:
            raise HTTPException(422, safe_validation_errors(error.errors()))
        colony = workshop_location(db, data)
        ensure_workshop_unique(db, data, exclude_id=workshop.id)
        filename = None
        previous_filename = workshop.photo_filename
        written = False
        try:
            if photo is not None:
                content, extension = verified_photo(photo)
                filename = uuid.uuid4().hex + extension
                workshop.photo_filename = filename
            workshop.name, workshop.normalized_name = data.name, normalize_name(data.name)
            workshop.email, workshop.street_number, workshop.colony_id = str(data.email).lower(), data.street_number, data.colony_id
            db.flush()
            if filename:
                write_photo(settings.upload_dir, filename, content)
                written = True
            record(db, user, 'workshop.updated', workshop.id)
            db.commit()
        except IntegrityError:
            db.rollback()
            if written: (settings.upload_dir / filename).unlink(missing_ok=True)
            raise HTTPException(409, 'Ya existe un taller con ese nombre o email')
        except Exception:
            db.rollback()
            if written: (settings.upload_dir / filename).unlink(missing_ok=True)
            raise
        if filename and previous_filename and previous_filename != filename:
            (settings.upload_dir / previous_filename).unlink(missing_ok=True)
        return workshop_view(workshop, colony[0], colony[1], colony[2])

    @app.post('/api/talleres/{workshop_id}/desactivar', **operation('deactivate_workshop'))
    def deactivate_workshop(workshop_id: int, user: WorkshopWrite, db: DB):
        workshop = scoped_workshop(db, user, workshop_id, lock=True)
        workshop.status = 'inactivo'
        user_ids = select(User.id).where(User.workshop_id == workshop.id)
        db.execute(update(Session).where(Session.user_id.in_(user_ids)).values(revoked=True))
        record(db, user, 'workshop.deactivated', workshop.id); db.commit()
        row = workshop_row(db, workshop.id, user)
        return workshop_view(*row)

    @app.post('/api/talleres/{workshop_id}/reactivar', **operation('reactivate_workshop'))
    def reactivate_workshop(workshop_id: int, request: Request, user: WorkshopReactivate, db: DB):
        if request.state.workshop_status != 'activo':
            if user.role_code != 'admin':
                raise HTTPException(403, 'Tu rol no permite realizar esta acción')
            if workshop_id != user.workshop_id:
                raise HTTPException(404, 'Taller no encontrado')
        workshop = scoped_workshop(db, user, workshop_id, lock=True)
        if workshop.status == 'inactivo':
            workshop.status = 'activo'
            record(db, user, 'workshop.reactivated', workshop.id)
        db.commit()
        return workshop_view(*workshop_row(db, workshop.id, user))

    @app.get('/api/talleres/{workshop_id}/foto', **operation('workshop_photo'))
    def workshop_photo(workshop_id: int, user: WorkshopRead, db: DB):
        workshop = db.scalar(select(Workshop).where(Workshop.id == workshop_id,
                            (Workshop.id == user.workshop_id) | (Workshop.registered_by_workshop_id == user.workshop_id)))
        if not workshop or not workshop.photo_filename: raise HTTPException(404, 'Foto no encontrada')
        if not re.fullmatch(r'[0-9a-f]{32}\.(jpg|png)', workshop.photo_filename): raise HTTPException(404, 'Foto no encontrada')
        target = settings.upload_dir / workshop.photo_filename
        if not target.is_file(): raise HTTPException(404, 'Foto no encontrada')
        record(db, user, 'workshop.photo.read', workshop_id); db.commit()
        return FileResponse(target, media_type='image/png' if target.suffix == '.png' else 'image/jpeg')

