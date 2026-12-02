from typing import Annotated, Literal
from uuid import uuid4
from fastapi import Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import select, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DBSession
from .models import Client, Vehicle, ClientVehicle
from .management import record
from .authorization import permission_dependency, require_permission
from .pagination import paginate
from .validation import clean_name, normalize_vin, normalize_plate
from .vehicle_photos import vehicle_payload, validated, save_photo, discard_photo
from .api_contract import operation


class ClientInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field(min_length=1, max_length=20)

    @field_validator('name')
    @classmethod
    def valid_name(cls, value):
        value = clean_name(value)
        if len(value) < 2: raise ValueError('Nombre de al menos dos caracteres')
        return value

    @field_validator('email', 'phone', mode='before')
    @classmethod
    def required_contact(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError('Campo obligatorio')
        return value.strip()


class ClientStatus(BaseModel):
    model_config = ConfigDict(extra='forbid')
    status: Literal['activo', 'suspendido', 'inactivo']


class NewClient(ClientInput):
    confirm_duplicates: bool = False


class VehicleDetailsInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    plate: str = Field(min_length=3, max_length=20)
    brand: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=80)
    version: str = Field(min_length=1, max_length=80)
    year: int = Field(ge=1886, le=2100)
    color: str = Field(min_length=1, max_length=50)
    mileage: int = Field(ge=0, le=2_000_000)

    @field_validator('plate', mode='before')
    @classmethod
    def valid_plate(cls, value): return normalize_plate(value)

    @field_validator('brand', 'model', 'version', 'color', mode='before')
    @classmethod
    def clean_vehicle_text(cls, value):
        if isinstance(value, str):
            value = clean_name(value)
            if not value: raise ValueError('Campo obligatorio')
        return value


class VehicleInput(VehicleDetailsInput):
    vin: str = Field(min_length=17, max_length=17)

    @field_validator('vin', mode='before')
    @classmethod
    def valid_vin(cls, value): return normalize_vin(value)


class VehicleUpdateInput(VehicleDetailsInput):
    """Campos de UC-CV-08; el VIN es identificador inmutable."""


class VehicleRegistration(VehicleInput):
    client_id: int = Field(gt=0)


def client_view(item):
    return dict(id=item.id, workshop_id=item.workshop_id, name=item.name,
                email=item.email, phone=item.phone, status=item.status, created_at=item.created_at)


def vehicle_view(item):
    return dict(id=item.id, workshop_id=item.workshop_id,
                vin=item.vin, system_vin=item.system_vin, plate=item.plate,
                brand=item.brand, model=item.model, version=item.version, year=item.year,
                color=item.color, mileage=item.mileage, status=item.status,
                foto_url=f'/api/vehicles/{item.id}/photo' if item.foto_url else None)


def scoped_client(db, user, client_id, lock=False):
    query = select(Client).where(Client.id == client_id, Client.workshop_id == user.workshop_id)
    if lock: query = query.with_for_update().execution_options(populate_existing=True)
    item = db.scalar(query)
    if not item: raise HTTPException(404, 'Cliente no encontrado')
    return item


VEHICLE_CONFLICT = 'No se pudo guardar el vehículo por un conflicto de unicidad'


def vehicle_duplicate_detail(db, workshop_id, plate, *, vin=None, exclude_id=None):
    plate_match = Vehicle.plate == plate
    vin_match = Vehicle.vin == vin if vin is not None else None
    matches = select(Vehicle.workshop_id, Vehicle.vin, Vehicle.plate).where(
        or_(plate_match, vin_match) if vin_match is not None else plate_match
    )
    if exclude_id is not None:
        matches = matches.where(Vehicle.id != exclude_id)
    rows = db.execute(matches).all()
    if not rows:
        return None
    fields = {}
    local = [item for item in rows if item.workshop_id == workshop_id]
    if vin is not None and any(item.vin == vin for item in local): fields['vin'] = 'El VIN ya está registrado'
    if any(item.plate == plate for item in local): fields['plate'] = 'La placa ya está registrada'
    if exclude_id is not None and 'plate' in fields:
        return {'code': 'duplicate_plate', 'field': 'plate', 'message': fields['plate']}
    message = ' y '.join(fields.values()) or VEHICLE_CONFLICT
    return {'code': 'duplicate_vehicle', 'fields': fields, 'message': message}


def create_vehicle(db, user, client_id, data, photo=None):
    # El bloqueo también lo utilizan cambios de status: serializa la asociación.
    customer = scoped_client(db, user, client_id, lock=True)
    if customer.status != 'activo': raise HTTPException(403, 'El cliente debe estar activo')
    duplicate = vehicle_duplicate_detail(db, user.workshop_id, data.plate, vin=data.vin)
    if duplicate: raise HTTPException(409, detail=duplicate)
    item = Vehicle(workshop_id=user.workshop_id,
                   system_vin=f'TM-{uuid4().hex[:16].upper()}',
                   **data.model_dump(exclude={'client_id'}))
    db.add(item)
    filename = None
    try:
        if photo:
            filename = save_photo(photo)
            item.foto_url = 'vehicles/' + filename
        db.flush()
        db.add(ClientVehicle(workshop_id=user.workshop_id, client_id=customer.id,
                             vehicle_id=item.id, created_by=user.id))
        record(db, user, 'vehicle.created', item.id)
        record(db, user, 'vehicle.associated', f'{item.id}:client:{customer.id}')
        db.commit()
    except IntegrityError:
        db.rollback()
        discard_photo(filename)
        detail = vehicle_duplicate_detail(db, user.workshop_id, data.plate, vin=data.vin)
        raise HTTPException(409, detail=detail or VEHICLE_CONFLICT)
    except Exception:
        db.rollback(); discard_photo(filename)
        raise
    return vehicle_view(item)


def register_m02(app, db_dependency, current_dependency, rate_limit):
    DB = Annotated[DBSession, Depends(db_dependency)]
    permit = permission_dependency(db_dependency, current_dependency)
    ClientRead = permit('clients.read')
    ClientWrite = permit('clients.write')
    ClientDeactivate = permit('clients.deactivate')
    VehicleWrite = permit('vehicles.write')

    @app.get('/api/clients', **operation('list_clients'))
    def list_clients(request: Request, user: ClientRead, db: DB, page: int = Query(1, ge=1, le=10_000),
                     size: int = Query(20, ge=1, le=100), search: str = Query('', max_length=120)):
        rate_limit(db, request, 'm02.lookup', 180, subject=f'{user.workshop_id}:{user.id}')
        conditions = [Client.workshop_id == user.workshop_id]
        if search.strip():
            conditions.append(or_(Client.name.contains(search.strip(), autoescape=True),
                                  Client.email.contains(search.strip(), autoescape=True),
                                  Client.phone.contains(search.strip(), autoescape=True)))
        total = db.scalar(select(func.count()).select_from(Client).where(*conditions))
        items = db.scalars(select(Client).where(*conditions).order_by(Client.id.desc()).offset((page-1)*size).limit(size)).all()
        result = dict(items=[client_view(item) for item in items], total=total, page=page, size=size)
        record(db, user, 'clients.read'); db.commit()
        return result

    @app.post('/api/clients', status_code=201, **operation('new_client'))
    def new_client(data: NewClient, request: Request, user: ClientWrite, db: DB):
        rate_limit(db, request, 'm02.duplicates', 60, subject=f'{user.workshop_id}:{user.id}')
        from .vehicle_cases import duplicate_clients
        matches, truncated = duplicate_clients(db, user, data)
        if matches and not data.confirm_duplicates:
            record(db, user, 'client.duplicates.detected'); db.commit()
            raise HTTPException(409, jsonable_encoder({'code':'potential_duplicates', 'message':'Existen clientes potencialmente duplicados. Confirma para continuar.', 'matches':matches, 'matches_truncated':truncated}))
        values = data.model_dump(exclude={'confirm_duplicates'})
        values['email'] = str(values['email']).lower()
        item = Client(workshop_id=user.workshop_id, status='activo', **values)
        db.add(item); db.flush()
        record(db, user, 'client.created', item.id); db.commit()
        return client_view(item)

    @app.get('/api/clients/{client_id}', **operation('read_client'))
    def read_client(client_id: int, request: Request, user: ClientRead, db: DB,
                    vehicle_page: int = Query(1, ge=1, le=10_000),
                    vehicle_size: int = Query(20, ge=1, le=100)):
        rate_limit(db, request, 'm02.relationships', 180, subject=f'{user.workshop_id}:{user.id}')
        item = scoped_client(db, user, client_id)
        result = client_view(item)
        query = select(Vehicle).join(ClientVehicle, ClientVehicle.vehicle_id == Vehicle.id).where(
            ClientVehicle.client_id == item.id, ClientVehicle.ended_at.is_(None),
            ClientVehicle.workshop_id == user.workshop_id, Vehicle.workshop_id == user.workshop_id)
        rows, total = paginate(db, query, Vehicle.id.desc(), vehicle_page, vehicle_size)
        result.update(vehicles=[vehicle_view(v) for v in db.scalars(rows)], vehicle_total=total,
                      vehicle_page=vehicle_page, vehicle_size=vehicle_size)
        record(db, user, 'client.read', item.id); db.commit()
        return result

    @app.put('/api/clients/{client_id}', **operation('update_client'))
    def update_client(client_id: int, data: ClientInput, user: ClientWrite, db: DB):
        item = scoped_client(db, user, client_id, lock=True)
        item.name = data.name
        item.email = str(data.email).lower()
        item.phone = data.phone
        record(db, user, 'client.updated', item.id); db.commit()
        return client_view(item)

    @app.patch('/api/clients/{client_id}/status', **operation('change_status'))
    def change_status(client_id: int, data: ClientStatus, user: ClientWrite, db: DB):
        item = scoped_client(db, user, client_id, lock=True)
        if data.status == 'inactivo' or item.status == 'inactivo':
            require_permission(db, user, 'clients.deactivate')
        item.status = data.status
        record(db, user, 'client.status.updated', item.id); db.commit()
        return client_view(item)

    @app.post('/api/clients/{client_id}/desactivar', **operation('deactivate_client'))
    def deactivate_client(client_id: int, user: ClientDeactivate, db: DB):
        item = scoped_client(db, user, client_id, lock=True)
        item.status = 'inactivo'
        record(db, user, 'client.deactivated', item.id); db.commit()
        return client_view(item)

    @app.post('/api/vehicles', status_code=201, **operation('register_vehicle', VehicleRegistration, multipart=True, photo=True, json_body=True))
    def register_vehicle(user: VehicleWrite, db: DB, payload: Annotated[tuple, Depends(vehicle_payload)]):
        data = validated(VehicleRegistration, payload[0])
        return create_vehicle(db, user, data.client_id, data, payload[1])

    @app.post('/api/clients/{client_id}/vehicles', status_code=201, **operation('associate_vehicle', VehicleInput, multipart=True, photo=True, json_body=True))
    def associate_vehicle(client_id: int, user: VehicleWrite, db: DB, payload: Annotated[tuple, Depends(vehicle_payload)]):
        data = validated(VehicleInput, payload[0])
        return create_vehicle(db, user, client_id, data, payload[1])

