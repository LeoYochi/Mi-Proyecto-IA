from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app import database, main
from app.audit_session import AuditedSession
from app.models import Audit, User, WorkOrder, WorkOrderPricing, WorkOrderResolution
from app.role_service import role_for
from app.security import passwords
from conftest import signin
from test_order_evidence import photograph
from test_work_orders import order_input, reception


def assigned_order(client, reception):
    created = client.post('/api/orders', headers=reception, json=order_input())
    assert created.status_code == 201
    path = f'/api/orders/{created.json()["id"]}'
    assert client.put(path + '/mechanic', headers=reception, json={'mechanic_id': 5}).status_code == 200
    return path, created.json()


def test_only_assigned_technician_can_complete_and_diagnosis_is_final(client, reception):
    path, original = assigned_order(client, reception)
    technician = signin(client, 5)
    admin = signin(client)
    valid = {'description': '  Desgaste en las pastillas  '}
    for headers in (reception, admin, signin(client, 2), signin(client, 6)):
        assert client.post(path + '/diagnosis', headers=headers, json=valid).status_code == 403
    with database.SessionLocal.begin() as db:
        for user_id, workshop in [(8, 1), (9, 2)]:
            db.add(User(id=user_id, workshop_id=workshop, name='Otro técnico', email=f'u{user_id}@example.com',
                        role=role_for(db, workshop, 'technician').id, password_hash=passwords.hash('Clave123')))
    for headers in (signin(client, 8), signin(client, 9, 'dos')):
        assert client.post(path + '/diagnosis', headers=headers, json=valid).status_code == 404
    for invalid in ({'description': '  '}, {'description': 'x' * 4001}, valid | {'status': 'activa'}):
        assert client.post(path + '/diagnosis', headers=technician, json=invalid).status_code == 422
    completed = client.post(path + '/diagnosis', headers=technician, json=valid)
    assert completed.status_code == 200, completed.text
    detail = completed.json()
    assert detail['status'] == 'completada'
    assert detail['diagnosis']['description'] == 'Desgaste en las pastillas'
    assert detail['diagnosis']['mechanic_id'] == 5
    assert detail['diagnosis']['diagnosed_at']
    assert detail['cancellation'] is None
    assert detail['folio'] == original['folio']
    assert client.get(path, headers=reception).json()['diagnosis'] == detail['diagnosis']
    assert client.post(path + '/diagnosis', headers=technician, json=valid).status_code == 409
    assert client.post(path + '/cancel', headers=admin, json={}).status_code == 409
    assert client.patch(path, headers=admin, json={'status': 'activa'}).status_code == 405
    with database.SessionLocal() as db:
        events = db.scalars(select(Audit.action).where(Audit.actor_id == 5,
                                                       Audit.action.in_(['order.completed', 'order.diagnosis.recorded']))).all()
        assert set(events) == {'order.completed', 'order.diagnosis.recorded'}


def test_cancel_preserves_order_and_private_evidence(client, reception, tmp_path, monkeypatch):
    monkeypatch.setattr(main.settings, 'upload_dir', tmp_path / 'workshops')
    path, original = assigned_order(client, reception)
    uploaded = client.post(path + '/evidence', headers=reception, files=[photograph('PNG', 'red')])
    assert uploaded.status_code == 201
    evidence = f'{path}/evidence/{uploaded.json()["items"][0]["id"]}'
    admin = signin(client)
    technician = signin(client, 5)
    for unauthorized in (reception, technician, signin(client, 2), signin(client, 6)):
        assert client.post(path + '/cancel', headers=unauthorized, json={}).status_code == 403
    assert client.post(path + '/cancel', headers=signin(client, 3, 'dos'), json={}).status_code == 404
    with TestClient(main.create_api(main.settings)) as restarted:
        result = restarted.post(path + '/cancel', headers=admin, json={'reason': '  Vehículo retirado  '})
        assert result.status_code == 200, result.text
        detail = result.json()
        assert detail['status'] == 'cancelada'
        assert detail['cancellation']['administrator_id'] == 1
        assert detail['cancellation']['reason'] == 'Vehículo retirado'
        assert detail['cancellation']['cancelled_at']
        for key in ('folio', 'client_id', 'vehicle_id', 'received_by_id', 'intake_at', 'intake_mileage', 'reason', 'observations'):
            assert detail[key] == original[key]
        assert detail['mechanic_id'] == 5
        assert restarted.get(evidence, headers=technician).status_code == 200
        assert restarted.get(path, headers=reception).json()['cancellation'] == detail['cancellation']
        assert restarted.post(path + '/diagnosis', headers=technician, json={'description': 'No procede'}).status_code == 409
        assert restarted.post(path + '/cancel', headers=admin, json={}).status_code == 409
    with database.SessionLocal() as db:
        assert db.scalar(select(Audit).where(Audit.action == 'order.cancelled', Audit.actor_id == 1)) is not None


def test_resolution_rolls_back_when_audit_cannot_commit(client, reception, monkeypatch):
    path, original = assigned_order(client, reception)
    technician = signin(client, 5)
    commit = AuditedSession.commit

    def fail_completion(db):
        if any(isinstance(item, Audit) and item.action == 'order.completed' for item in db.new):
            raise SQLAlchemyError('simulated commit failure')
        return commit(db)

    monkeypatch.setattr(AuditedSession, 'commit', fail_completion)
    assert client.post(path + '/diagnosis', headers=technician, json={'description': 'Diagnóstico'}).status_code == 503
    with database.SessionLocal() as db:
        assert db.get(WorkOrder, original['id']).status == 'activa'
        assert db.get(WorkOrderResolution, original['id']) is None
        assert db.scalar(select(Audit).where(Audit.action == 'order.diagnosis.recorded')) is None


def test_diagnosis_and_cancellation_race_has_one_winner(client, reception, tmp_path, monkeypatch):
    path, original = assigned_order(client, reception)
    headers = {'diagnosis': signin(client, 5), 'cancel': signin(client)}
    payload = {'diagnosis': {'description': 'Diagnóstico',
                             'concepts': [{'description': 'Refacción', 'cost': '12.50'}]}, 'cancel': {}}
    engine = create_engine(f'sqlite:///{tmp_path / "resolution.sqlite"}', connect_args={'timeout': 15})
    with database.SessionLocal() as db, engine.connect() as target:
        db.connection().connection.driver_connection.backup(target.connection.driver_connection)
    monkeypatch.setattr(database, 'SessionLocal', sessionmaker(bind=engine, class_=AuditedSession, expire_on_commit=False))
    barrier = Barrier(2)

    def transition(action):
        with TestClient(main.app) as browser:
            barrier.wait(timeout=10)
            return browser.post(f'{path}/{action}', headers=headers[action], json=payload[action])

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(transition, payload))
    assert sorted(response.status_code for response in responses) == [200, 409]
    with database.SessionLocal() as db:
        resolution = db.get(WorkOrderResolution, original['id'])
        assert db.get(WorkOrder, original['id']).status == resolution.status
        assert (resolution.actor_id, resolution.note) in [(5, 'Diagnóstico'), (1, '')]
        pricing = db.get(WorkOrderPricing, original['id'])
        assert (pricing is not None) == (resolution.status == 'completada')
    engine.dispose()
