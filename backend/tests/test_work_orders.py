from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app import database, main
from app.audit_session import AuditedSession
from app.models import Audit, Client, ClientVehicle, Grant, User, Vehicle, WorkOrder, Workshop
from app.role_service import role_for
from app.security import passwords
from conftest import signin


@pytest.fixture
def reception(client):
    with database.SessionLocal.begin() as db:
        for uid, workshop, code in [(4, 1, 'receptionist'), (5, 1, 'technician'), (6, 1, 'advisor'), (7, 2, 'receptionist')]:
            db.add(User(id=uid, workshop_id=workshop, role=role_for(db, workshop, code).id,
                        name=f'Operador {uid}', email=f'u{uid}@example.com', password_hash=passwords.hash('Clave123')))
        for key, workshop in [(11, 1), (12, 1), (13, 2)]:
            db.add(Client(id=key, workshop_id=workshop, name=f'Persona {key}',
                          email=f'cliente{key}@example.com', phone='5512345678'))
        for key, workshop in [(21, 1), (23, 2)]:
            db.add(Vehicle(id=key, workshop_id=workshop, plate=f'ABC{key}', vin=f'1HGCM82633A0043{key}',
                           system_vin=f'TM-{key}', brand='Honda', model='Civic', version='Base',
                           year=2020, color='Azul', mileage=100))
        db.flush()
        db.add_all([ClientVehicle(workshop_id=1, client_id=11, vehicle_id=21),
                    ClientVehicle(workshop_id=2, client_id=13, vehicle_id=23)])
    return signin(client, 4)


def order_input(**changes):
    return {'client_id': 11, 'vehicle_id': 21, 'intake_at': datetime.now(timezone.utc).isoformat(),
            'intake_mileage': 100, 'reason': 'Ruido al frenar', 'observations': 'Recibido con llave'} | changes


def test_create_search_pagination_and_sequence(client, reception):
    first = client.post('/api/orders', headers=reception, json=order_input())
    assert first.status_code == 201, first.text
    item = first.json()
    assert (item['folio'], item['status'], item['received_by_id'], item['mechanic_id']) == ('000001', 'activa', 4, None)
    with database.SessionLocal.begin() as db:
        db.get(WorkOrder, item['id']).status = 'cancelada'
    second = client.post('/api/orders', headers=reception, json=order_input())
    assert second.status_code == 201
    assert second.json()['folio'] == '000002'
    other = client.post('/api/orders', headers=signin(client, 7, 'dos'), json=order_input(client_id=13, vehicle_id=23))
    assert other.status_code == 201
    assert other.json()['folio'] == '000001'

    admin = signin(client)
    for search, expected in [('000001', 1), ('Persona 11', 2), ('ABC21', 2), ('Honda', 2), ('ABC23', 0)]:
        listing = client.get('/api/orders', headers=admin, params={'search': search, 'page': 1, 'size': 1}).json()
        assert listing['total'] == expected
        assert len(listing['items']) == min(expected, 1)
    detail = client.get(f'/api/orders/{item["id"]}', headers=admin).json()
    assert (detail['status'], detail['reason']) == ('cancelada', 'Ruido al frenar')
    with database.SessionLocal() as db:
        assert db.get(Workshop, 1).last_order_folio == 2
        assert db.scalar(select(Audit).where(Audit.action == 'order.created', Audit.actor_id == 4,
                                            Audit.target == str(item['id']))) is not None


def test_rejects_invalid_relationships_states_and_managed_fields(client, reception):
    for changes, status in [
        ({'client_id': 12}, 409), ({'client_id': 13}, 404), ({'vehicle_id': 23}, 404),
        ({'status': 'completada'}, 422), ({'workshop_id': 2}, 422), ({'mechanic_id': 5}, 422),
        ({'folio': 99}, 422), ({'intake_mileage': -1}, 422), ({'reason': '   '}, 422),
    ]:
        assert client.post('/api/orders', headers=reception, json=order_input(**changes)).status_code == status
    with database.SessionLocal.begin() as db:
        db.get(Client, 11).status = 'suspendido'
    assert client.post('/api/orders', headers=reception, json=order_input()).status_code == 409
    with database.SessionLocal.begin() as db:
        db.get(Client, 11).status = 'activo'
        db.get(Vehicle, 21).status = 'inactivo'
    assert client.post('/api/orders', headers=reception, json=order_input()).status_code == 409
    with database.SessionLocal.begin() as db:
        assert db.get(Workshop, 1).last_order_folio == 0
        db.get(Vehicle, 21).status = 'activo'
    assert client.post('/api/orders', headers=reception, json=order_input()).json()['folio'] == '000001'


def test_order_permissions_and_assignment_scope(client, reception):
    item = client.post('/api/orders', headers=reception, json=order_input()).json()
    detail = f'/api/orders/{item["id"]}'
    technician = signin(client, 5)
    assert client.get('/api/orders', headers=technician).json()['total'] == 0
    assert client.get(detail, headers=technician).status_code == 404
    with database.SessionLocal.begin() as db:
        db.get(WorkOrder, item['id']).mechanic_id = 5
    assert client.get(detail, headers=technician).json()['mechanic_name'] == 'Operador 5'
    assert client.get('/api/orders', headers=technician).json()['total'] == 1
    for uid in (1, 2, 5, 6):
        headers = signin(client, uid)
        assert client.post('/api/orders', headers=headers, json=order_input()).status_code == 403
        if uid in (2, 6):
            assert client.get('/api/orders', headers=headers).status_code == 403
    foreign = signin(client, 3, 'dos')
    assert client.get('/api/orders', headers=foreign).json()['total'] == 0
    assert client.get(detail, headers=foreign).status_code == 404
    with database.SessionLocal.begin() as db:
        db.delete(db.get(Grant, (1, 'receptionist', 'orders.open')))
    assert client.get('/api/orders', headers=reception).status_code == 403


def test_concurrent_orders_and_persistent_counter(client, reception, tmp_path, monkeypatch):
    engine = create_engine(f'sqlite:///{tmp_path / "work_orders.sqlite"}', connect_args={'timeout': 15})
    with database.SessionLocal() as db, engine.connect() as target:
        db.connection().connection.driver_connection.backup(target.connection.driver_connection)
    monkeypatch.setattr(database, 'SessionLocal', sessionmaker(bind=engine, class_=AuditedSession, expire_on_commit=False))
    barrier = Barrier(4)

    def record_order():
        with TestClient(main.app) as browser:
            barrier.wait(timeout=10)
            response = browser.post('/api/orders', headers=reception, json=order_input())
        assert response.status_code == 201, response.text
        return response.json()['folio']

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sorted(pool.map(lambda _: record_order(), range(4))) == ['000001', '000002', '000003', '000004']
    engine.dispose()
    with TestClient(main.create_api(main.settings)) as restarted:
        assert restarted.get('/api/orders', headers=reception).json()['total'] == 4
        assert restarted.post('/api/orders', headers=reception, json=order_input()).json()['folio'] == '000005'
    engine.dispose()
