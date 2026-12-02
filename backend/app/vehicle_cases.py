"""Casos de consulta, actualización, propietarios y detección automática de M02."""
import re
from typing import Annotated
from fastapi import Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DBSession
from .models import Client, Vehicle, ClientVehicle, utcnow
from .management import record
from .authorization import permission_dependency
from .m02 import (
    ClientInput, VehicleUpdateInput, VEHICLE_CONFLICT, client_view, vehicle_view,
    scoped_client, vehicle_duplicate_detail,
)
from .pagination import paginate
from .api_contract import operation
from .validation import client_match_keys, normalize_vin, normalize_plate
from .vehicle_photos import vehicle_payload, validated, save_photo, discard_photo, photo_directory, retire_photo
from fastapi.responses import FileResponse
from pathlib import Path

def duplicate_clients(db, user, data):
    name, email, phone = client_match_keys(data.name, str(data.email), data.phone)
    has_phone = any(character.isdecimal() for character in data.phone)
    conditions = [Client.name_key == name, Client.email_key == email]
    if has_phone:
        conditions.append(Client.phone_key == phone)
    query = select(Client).where(Client.workshop_id == user.workshop_id, or_(*conditions)).order_by(Client.id).limit(101)
    matches = []
    for item in db.scalars(query):
        reasons = []
        if item.name_key == name: reasons.append('nombre')
        if has_phone and item.phone_key == phone: reasons.append('teléfono')
        if item.email_key == email: reasons.append('email')
        matches.append({**client_view(item), 'reasons':reasons})
    return matches[:100], len(matches) > 100


def scoped_vehicle(db, user, vehicle_id, lock=False):
    query = select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.workshop_id == user.workshop_id)
    if lock: query = query.with_for_update().execution_options(populate_existing=True)
    item = db.scalar(query)
    if not item: raise HTTPException(404, 'Vehículo no encontrado')
    return item


def current_relation(db, user, vehicle_id):
    return db.scalar(select(ClientVehicle).where(ClientVehicle.workshop_id == user.workshop_id,
        ClientVehicle.vehicle_id == vehicle_id, ClientVehicle.ended_at.is_(None)))


def relation_view(item):
    return dict(id=item.id, workshop_id=item.workshop_id, client_id=item.client_id,
                vehicle_id=item.vehicle_id, started_at=item.started_at, ended_at=item.ended_at,
                created_by=item.created_by)


class OwnerInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    client_id: int = Field(gt=0)


def register_vehicle_cases(app, db_dependency, current_dependency, rate_limit):
    DB = Annotated[DBSession, Depends(db_dependency)]
    permit = permission_dependency(db_dependency, current_dependency)
    VehicleOwn = permit('vehicles.own')
    ClientWrite = permit('clients.write')
    VehicleRead = permit('vehicles.read')
    VehicleWrite = permit('vehicles.write')
    VehicleDeactivate = permit('vehicles.deactivate')

    @app.get('/api/me/vehicles', **operation('own_vehicles'))
    def own_vehicles(request: Request, user: VehicleOwn, db: DB, page: int = Query(1, ge=1, le=10_000),
                     size: int = Query(20, ge=1, le=100)):
        rate_limit(db, request, 'm02.lookup', 180, subject=f'{user.workshop_id}:{user.id}')
        query = select(Vehicle).join(
            ClientVehicle, (ClientVehicle.vehicle_id == Vehicle.id)
            & (ClientVehicle.workshop_id == Vehicle.workshop_id)
        ).join(
            Client, (Client.id == ClientVehicle.client_id)
            & (Client.workshop_id == ClientVehicle.workshop_id)
        ).where(
            Vehicle.workshop_id == user.workshop_id,
            Client.user_id == user.id,
            ClientVehicle.ended_at.is_(None),
        )
        total = db.scalar(select(func.count()).select_from(query.subquery()))
        vehicles = db.scalars(query.order_by(Vehicle.id.desc()).offset((page - 1) * size).limit(size))
        items = []
        for vehicle in vehicles:
            item = vehicle_view(vehicle)
            del item['foto_url'], item['workshop_id']
            items.append(item)
        record(db, user, 'client.own_vehicles.read', user.id)
        db.commit()
        return dict(items=items, total=total, page=page, size=size)

    @app.post('/api/clients/duplicates', **operation('detect_duplicates'))
    def detect_duplicates(data: ClientInput, request: Request, user: ClientWrite, db: DB):
        rate_limit(db, request, 'm02.duplicates', 60, subject=f'{user.workshop_id}:{user.id}')
        matches, truncated = duplicate_clients(db, user, data)
        record(db, user, 'client.duplicates.checked', 'clients'); db.commit()
        return {'matches':matches, 'matches_truncated':truncated, 'can_continue':True}

    @app.get('/api/vehicles', **operation('find_vehicles'))
    def find_vehicles(request: Request, user: VehicleRead, db: DB, search: str = Query('', max_length=120),
                      vin: str | None = None, plate: str | None = None,
                      page: int = Query(1, ge=1, le=10_000), size: int = Query(20, ge=1, le=100)):
        rate_limit(db, request, 'm02.lookup', 180, subject=f'{user.workshop_id}:{user.id}')
        conditions = [Vehicle.workshop_id == user.workshop_id]
        try:
            if vin: conditions.append(Vehicle.vin == normalize_vin(vin))
            if plate: conditions.append(Vehicle.plate == normalize_plate(plate))
        except ValueError as error: raise HTTPException(422, str(error))
        term = search.strip()
        if term:
            plate_term = re.sub(r'[\s-]+', '', term.upper())
            conditions.append(or_(Vehicle.vin.contains(term.upper(), autoescape=True),
                Vehicle.plate.contains(plate_term or term, autoescape=True),
                Vehicle.brand.contains(term, autoescape=True), Vehicle.model.contains(term, autoescape=True)))
        total = db.scalar(select(func.count()).select_from(Vehicle).where(*conditions))
        items = db.scalars(select(Vehicle).where(*conditions).order_by(Vehicle.id.desc()).offset((page-1)*size).limit(size))
        result = dict(items=[vehicle_view(v) for v in items], total=total, page=page, size=size)
        record(db, user, 'vehicles.read', 'vehicles'); db.commit()
        return result

    @app.get('/api/vehicles/{vehicle_id}', **operation('read_vehicle'))
    def read_vehicle(vehicle_id: int, user: VehicleRead, db: DB):
        item = scoped_vehicle(db, user, vehicle_id)
        result = vehicle_view(item)
        record(db, user, 'vehicle.read', f'vehicle:{item.id}'); db.commit()
        return result

    @app.put('/api/vehicles/{vehicle_id}', **operation('update_vehicle', VehicleUpdateInput, multipart=True, photo=True, json_body=True))
    def update_vehicle(vehicle_id: int, user: VehicleWrite, db: DB, payload: Annotated[tuple, Depends(vehicle_payload)]):
        data = validated(VehicleUpdateInput, payload[0])
        item = scoped_vehicle(db, user, vehicle_id, lock=True)
        if item.status != 'activo': raise HTTPException(403, 'El vehículo debe estar activo')
        duplicate = vehicle_duplicate_detail(db, user.workshop_id, data.plate, exclude_id=vehicle_id)
        if duplicate:
            raise HTTPException(409, detail=duplicate)
        filename = None
        previous_photo = item.foto_url
        for key, value in data.model_dump().items(): setattr(item, key, value)
        try:
            if payload[1]:
                filename = save_photo(payload[1])
                item.foto_url = 'vehicles/' + filename
            record(db, user, 'vehicle.updated', f'vehicle:{item.id}'); db.commit()
        except IntegrityError:
            db.rollback()
            discard_photo(filename)
            detail = vehicle_duplicate_detail(db, user.workshop_id, data.plate, exclude_id=vehicle_id)
            raise HTTPException(409, detail=detail or VEHICLE_CONFLICT)
        except Exception:
            db.rollback(); discard_photo(filename)
            raise
        if filename and previous_photo: retire_photo(previous_photo)
        return vehicle_view(item)

    @app.get('/api/vehicles/{vehicle_id}/photo', **operation('vehicle_photo'))
    def vehicle_photo(vehicle_id: int, user: VehicleRead, db: DB):
        item = scoped_vehicle(db, user, vehicle_id)
        if not item.foto_url or not re.fullmatch(r'vehicles/[0-9a-f]{32}\.(jpg|png)', item.foto_url):
            raise HTTPException(404, 'Foto no encontrada')
        target = photo_directory() / Path(item.foto_url).name
        if not target.is_file(): raise HTTPException(404, 'Foto no encontrada')
        record(db, user, 'vehicle.photo.read', f'vehicle:{item.id}'); db.commit()
        return FileResponse(target, media_type='image/png' if target.suffix == '.png' else 'image/jpeg')

    @app.post('/api/vehicles/{vehicle_id}/desactivar', **operation('deactivate_vehicle'))
    def deactivate_vehicle(vehicle_id: int, user: VehicleDeactivate, db: DB):
        item = scoped_vehicle(db, user, vehicle_id, lock=True)
        item.status = 'inactivo'
        record(db, user, 'vehicle.deactivated', f'vehicle:{item.id}'); db.commit()
        return vehicle_view(item)

    @app.post('/api/vehicles/{vehicle_id}/owner', **operation('change_owner'))
    def change_owner(vehicle_id: int, data: OwnerInput, user: VehicleWrite, db: DB):
        new_owner = scoped_client(db, user, data.client_id, lock=True)
        if new_owner.status != 'activo': raise HTTPException(403, 'El cliente debe estar activo')
        item = scoped_vehicle(db, user, vehicle_id, lock=True)
        if item.status != 'activo': raise HTTPException(403, 'El vehículo debe estar activo')
        previous = current_relation(db, user, item.id)
        if previous and previous.client_id == new_owner.id: raise HTTPException(409, 'El cliente ya tiene la relación vigente')
        moment = utcnow()
        if previous:
            previous.ended_at = moment
            db.flush()  # liberar la clave única de relación vigente antes del INSERT
        current = ClientVehicle(workshop_id=user.workshop_id, vehicle_id=item.id,
            client_id=new_owner.id, started_at=moment, created_by=user.id)
        db.add(current)
        try:
            db.flush()
            record(db, user, 'vehicle.owner.changed', f'vehicle:{item.id}/client:{new_owner.id}'); db.commit()
        except IntegrityError:
            db.rollback(); raise HTTPException(409, 'La relación vigente cambió. Actualiza la consulta')
        return relation_view(current)

    @app.get('/api/clients/{client_id}/vehicles', **operation('client_vehicles'))
    def client_vehicles(client_id: int, request: Request, user: VehicleRead, db: DB, history: bool = False,
                        page: int = Query(1, ge=1, le=10_000), size: int = Query(20, ge=1, le=100)):
        rate_limit(db, request, 'm02.relationships', 180, subject=f'{user.workshop_id}:{user.id}')
        scoped_client(db, user, client_id)
        query = select(Vehicle,ClientVehicle).join(ClientVehicle, ClientVehicle.vehicle_id == Vehicle.id).where(
            Vehicle.workshop_id == user.workshop_id, ClientVehicle.workshop_id == user.workshop_id,
            ClientVehicle.client_id == client_id)
        if not history: query = query.where(ClientVehicle.ended_at.is_(None))
        rows, total = paginate(db, query, ClientVehicle.id.desc(), page, size)
        result = [{'vehicle':vehicle_view(v), 'relationship':relation_view(r)} for v,r in db.execute(rows)]
        record(db, user, 'client.vehicles.read', f'client:{client_id}'); db.commit()
        return {'items':result, 'total':total, 'page':page, 'size':size}

    @app.get('/api/vehicles/{vehicle_id}/client', **operation('vehicle_client'))
    def vehicle_client(vehicle_id: int, user: VehicleRead, db: DB):
        scoped_vehicle(db, user, vehicle_id)
        relation = current_relation(db, user, vehicle_id)
        result = {'relationship':relation_view(relation) if relation else None,
                  'client':client_view(scoped_client(db, user, relation.client_id)) if relation else None}
        record(db, user, 'vehicle.client.read', f'vehicle:{vehicle_id}'); db.commit()
        return result

    @app.get('/api/vehicles/{vehicle_id}/ownership-history', **operation('owner_history'))
    def owner_history(vehicle_id: int, request: Request, user: VehicleRead, db: DB,
                      page: int = Query(1, ge=1, le=10_000), size: int = Query(20, ge=1, le=100)):
        rate_limit(db, request, 'm02.relationships', 180, subject=f'{user.workshop_id}:{user.id}')
        scoped_vehicle(db, user, vehicle_id)
        query = select(ClientVehicle, Client).join(Client, (Client.id == ClientVehicle.client_id) & (Client.workshop_id == ClientVehicle.workshop_id)).where(
            ClientVehicle.vehicle_id == vehicle_id, ClientVehicle.workshop_id == user.workshop_id)
        rows, total = paginate(db, query, ClientVehicle.id.desc(), page, size)
        result = [{**relation_view(r), 'client_name':c.name} for r,c in db.execute(rows)]
        record(db, user, 'vehicle.history.read', f'vehicle:{vehicle_id}'); db.commit()
        return {'items':result, 'total':total, 'page':page, 'size':size}

    @app.get('/api/vehicles/{vehicle_id}/summary', **operation('summary'))
    def summary(vehicle_id: int, user: VehicleRead, db: DB):
        item = scoped_vehicle(db, user, vehicle_id)
        relation = current_relation(db, user, vehicle_id)
        owner = scoped_client(db, user, relation.client_id) if relation else None
        result = {'vehicle':{**vehicle_view(item), 'created_at':item.created_at},
            'current_client':client_view(owner) if owner else None,
            'current_relationship':relation_view(relation) if relation else None,
            'available_for_new_operations':bool(item.status == 'activo' and owner and owner.status == 'activo')}
        record(db, user, 'vehicle.summary.read', f'vehicle:{vehicle_id}'); db.commit()
        return result

