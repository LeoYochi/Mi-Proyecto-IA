from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app import database, main
from app.audit_session import AuditedSession
from app.models import Audit, User, WorkOrder, WorkOrderEvidence
from app.role_service import role_for
from app.security import passwords
from conftest import signin
from test_work_orders import order_input, reception


def photograph(format, color):
    buffer = BytesIO()
    Image.new('RGB', (10, 10), color).save(buffer, format=format)
    if format == 'PNG':
        return ('photos', ('foto.png', buffer.getvalue(), 'image/png'))
    return ('photos', ('foto.jpg', buffer.getvalue(), 'image/jpeg'))


def create(client, reception):
    response = client.post('/api/orders', headers=reception, json=order_input())
    assert response.status_code == 201
    return response.json()


def test_correct_intake_only_and_reject_closed_orders(client, reception):
    original = create(client, reception)
    endpoint = f'/api/orders/{original["id"]}/intake'
    changes = {key: order_input()[key] for key in ('intake_at', 'intake_mileage', 'reason', 'observations')}
    changes.update(intake_mileage=220, reason='Ruido confirmado')
    assert client.put(endpoint, headers=reception, json=changes | {'client_id': 12}).status_code == 422
    assert client.put(endpoint, headers=signin(client), json=changes).status_code == 403
    result = client.put(endpoint, headers=reception, json=changes)
    assert result.status_code == 200
    corrected = result.json()
    assert (corrected['intake_mileage'], corrected['reason']) == (220, 'Ruido confirmado')
    for key in ('id', 'folio', 'client_id', 'vehicle_id', 'received_by_id', 'status'):
        assert corrected[key] == original[key]
    for status in ('cancelada', 'completada'):
        with database.SessionLocal.begin() as db:
            db.get(WorkOrder, original['id']).status = status
        assert client.put(endpoint, headers=reception, json=changes).status_code == 409
        assert client.put(endpoint.replace('/intake', '/mechanic'), headers=reception, json={'mechanic_id': 5}).status_code == 409
    with database.SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Audit).where(Audit.action == 'order.intake.updated')) == 1


def test_private_gallery_assignment_and_reassignment(client, reception, tmp_path, monkeypatch):
    monkeypatch.setattr(main.settings, 'upload_dir', tmp_path / 'workshops')
    original = create(client, reception)
    path = f'/api/orders/{original["id"]}'
    with database.SessionLocal.begin() as db:
        for uid, workshop, active in [(8, 1, True), (9, 2, True), (10, 1, False)]:
            db.add(User(id=uid, workshop_id=workshop, role=role_for(db, workshop, 'technician').id, active=active,
                        name=f'Técnico {uid}', email=f'u{uid}@example.com', password_hash=passwords.hash('Clave123')))
    assert {item['id'] for item in client.get('/api/orders/mechanics', headers=reception).json()['items']} == {5, 8}
    for invalid in (1, 9, 10):
        assert client.put(path + '/mechanic', headers=reception, json={'mechanic_id': invalid}).status_code == 422
    assert client.put(path + '/mechanic', headers=reception, json={'mechanic_id': 5}).status_code == 200
    stored = client.post(path + '/evidence', headers=reception, files=[photograph('PNG', 'red'), photograph('JPEG', 'blue')])
    assert stored.status_code == 201, stored.text
    one, two = stored.json()['items']
    url = f'{path}/evidence/{one["id"]}'
    other = f'{path}/evidence/{two["id"]}'
    assert client.get(url).status_code == 401
    assert client.get(url, headers=signin(client, 3, 'dos')).status_code == 404
    tech = signin(client, 5)
    tech_new = signin(client, 8)
    assert client.get(url, headers=tech).headers['Cache-Control'] == 'no-store'
    assert client.get(url, headers=tech_new).status_code == 404
    assert client.delete(url, headers=tech).status_code == 403
    assert client.post(path + '/evidence', headers=tech, files=[photograph('PNG', 'red')]).status_code == 403
    assert client.put(path + '/mechanic', headers=tech, json={'mechanic_id': 8}).status_code == 403
    assert client.put(path + '/mechanic', headers=reception, json={'mechanic_id': 8}).status_code == 200
    assert client.get(path, headers=tech).status_code == 404
    assert client.get(url, headers=tech).status_code == 404
    with TestClient(main.create_api(main.settings)) as restarted:
        assert restarted.get(path + '/evidence', headers=tech_new).json()['total'] == 2
        image = restarted.get(other, headers=tech_new)
        assert image.headers['content-type'] == 'image/jpeg'
        assert image.content.startswith(b'\xff\xd8')
    with database.SessionLocal.begin() as db:
        db.get(WorkOrder, original['id']).status = 'completada'
    assert client.delete(url, headers=reception).status_code == 409
    assert client.post(path + '/evidence', headers=reception, files=[photograph('PNG', 'red')]).status_code == 409
    with database.SessionLocal.begin() as db:
        db.get(WorkOrder, original['id']).status = 'activa'
    assert client.delete(url, headers=reception).status_code == 204
    assert client.get(url, headers=tech_new).status_code == 404
    assert len(list((tmp_path / 'order-evidence').iterdir())) == 1


def test_invalid_batch_cleans_files_and_body_limit(client, reception, tmp_path, monkeypatch):
    monkeypatch.setattr(main.settings, 'upload_dir', tmp_path / 'workshops')
    item = create(client, reception)
    path = f'/api/orders/{item["id"]}/evidence'
    invalid = ('photos', ('fake.png', b'texto', 'image/png'))
    response = client.post(path, headers=reception, files=[photograph('PNG', 'red'), invalid])
    assert response.status_code == 422
    assert list((tmp_path / 'order-evidence').iterdir()) == []
    with database.SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(WorkOrderEvidence)) == 0
    monkeypatch.setattr(main.settings, 'order_evidence_request_max_bytes', 100)
    assert client.post(path, headers=reception, files=[photograph('PNG', 'red')]).status_code == 413


def test_database_failure_preserves_existing_files_and_cleans_new_files(client, reception, tmp_path, monkeypatch):
    monkeypatch.setattr(main.settings, 'upload_dir', tmp_path / 'workshops')
    order = create(client, reception)
    path = f'/api/orders/{order["id"]}/evidence'
    saved = client.post(path, headers=reception, files=[photograph('PNG', 'red')]).json()['items'][0]
    target = f'{path}/{saved["id"]}'
    commit = AuditedSession.commit

    def fail_evidence_commit(db):
        if any(isinstance(item, Audit) and item.action.startswith('order.evidence.') for item in db.new):
            raise SQLAlchemyError('simulated commit failure')
        return commit(db)

    monkeypatch.setattr(AuditedSession, 'commit', fail_evidence_commit)
    assert client.post(path, headers=reception, files=[photograph('PNG', 'blue')]).status_code == 503
    assert client.delete(target, headers=reception).status_code == 503
    assert client.get(target, headers=reception).status_code == 200
    assert client.get(path, headers=reception).json()['total'] == 1
    assert len(list((tmp_path / 'order-evidence').iterdir())) == 1
