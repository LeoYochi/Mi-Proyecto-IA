from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app import database, main
from app.audit_session import AuditedSession
from app.models import Audit, WorkOrder, WorkOrderConcept, WorkOrderPricing, WorkOrderResolution
from conftest import signin
from test_work_order_resolutions import assigned_order
from test_work_orders import reception


def test_pricing_is_calculated_saved_and_read_only(client, reception):
    path, original = assigned_order(client, reception)
    technician, admin = signin(client, 5), signin(client)
    payload = {'description': 'Reparación de frenos', 'concepts': [
        {'description': 'Balatas', 'cost': '300.00'},
        {'description': 'Discos', 'cost': '800.00'},
        {'description': 'Mano de obra', 'cost': '500.00'},
    ]}
    for unauthorized in (reception, admin, signin(client, 3, 'dos')):
        assert client.post(path + '/diagnosis', headers=unauthorized, json=payload).status_code == 403
    result = client.post(path + '/diagnosis', headers=technician, json=payload)
    assert result.status_code == 200, result.text
    detail = result.json()
    assert detail['status'] == 'completada'
    assert detail['diagnosis']['description'] == payload['description']
    pricing = detail['pricing']
    assert (pricing['subtotal'], pricing['tax_rate'], pricing['tax'], pricing['total']) == (
        '1600.00', '0.1600', '256.00', '1856.00',
    )
    assert [(item['description'], item['cost']) for item in pricing['concepts']] == [
        ('Balatas', '300.00'), ('Discos', '800.00'), ('Mano de obra', '500.00'),
    ]
    assert all(item['created_at'] for item in pricing['concepts'])
    with TestClient(main.create_api(main.settings)) as restarted:
        assert restarted.get(path, headers=admin).json()['pricing'] == pricing
        assert restarted.get(path, headers=reception).json()['pricing'] == pricing
        assert restarted.get(path, headers=signin(client, 3, 'dos')).status_code == 404
        assert restarted.post(path + '/diagnosis', headers=technician, json=payload).status_code == 409
    with database.SessionLocal() as db:
        assert db.get(WorkOrderPricing, original['id']).total == Decimal('1856.00')
        assert db.scalar(select(Audit).where(Audit.action == 'order.pricing.finalized', Audit.actor_id == 5)) is not None


def test_rejects_bad_prices_and_client_supplied_totals(client, reception):
    path, original = assigned_order(client, reception)
    headers = signin(client, 5)
    base = {'description': 'Diagnóstico'}
    for value in ('-1', '0.001', '1.230', '10000000000.00', 'NaN', 'Infinity', True):
        invalid = base | {'concepts': [{'description': 'Refacción', 'cost': value}]}
        assert client.post(path + '/diagnosis', headers=headers, json=invalid).status_code == 422
    for invalid in (base | {'total': '1.00'}, base | {'tax_rate': '0.01'},
                    base | {'concepts': [{'description': '  ', 'cost': '1.00'}]},
                    base | {'concepts': [{'description': 'Refacción', 'cost': '0.01', 'subtotal': '0.00'}]},
                    base | {'concepts': [{'description': 'Refacción', 'cost': '9999999999.99'}] * 90}):
        assert client.post(path + '/diagnosis', headers=headers, json=invalid).status_code == 422
    large = base | {'concepts': [{'description': 'x' * 500, 'cost': '0.00'}] * 1050}
    assert client.post(path + '/diagnosis', headers=headers, json=large).status_code == 413
    with database.SessionLocal() as db:
        assert db.get(WorkOrder, original['id']).status == 'activa'
        assert db.get(WorkOrderPricing, original['id']) is None
    payload = base | {'concepts': [{'description': 'Pieza', 'cost': '0.01'}, {'description': 'Trabajo', 'cost': '0.03'}]}
    pricing = client.post(path + '/diagnosis', headers=headers, json=payload).json()['pricing']
    assert (pricing['subtotal'], pricing['tax'], pricing['total']) == ('0.04', '0.01', '0.05')


def test_zero_cost_is_distinct_from_a_historical_order(client, reception):
    historical, original = assigned_order(client, reception)
    current, _ = assigned_order(client, reception)
    headers = signin(client, 5)
    with database.SessionLocal.begin() as db:
        db.get(WorkOrder, original['id']).status = 'completada'
        db.add(WorkOrderResolution(order_id=original['id'], actor_id=5, status='completada', note='Histórico'))
    original_view = client.get(historical, headers=reception).json()
    assert original_view['pricing'] is None
    assert original_view['diagnosis']['description'] == 'Histórico'
    assert client.post(historical + '/diagnosis', headers=headers, json={'description': 'Nuevo'}).status_code == 409
    result = client.post(current + '/diagnosis', headers=headers, json={'description': 'Inspección sin cargo', 'concepts': []})
    assert result.status_code == 200
    assert result.json()['pricing'] == {
        'concepts': [], 'subtotal': '0.00', 'tax_rate': '0.1600', 'tax': '0.00', 'total': '0.00',
    }


def test_costs_rollback_with_diagnosis(client, reception, monkeypatch):
    path, original = assigned_order(client, reception)
    headers = signin(client, 5)
    commit = AuditedSession.commit

    def fail_completion(db):
        if any(isinstance(item, Audit) and item.action == 'order.pricing.finalized' for item in db.new):
            raise SQLAlchemyError('simulated commit failure')
        return commit(db)

    monkeypatch.setattr(AuditedSession, 'commit', fail_completion)
    payload = {'description': 'Diagnóstico', 'concepts': [{'description': 'Refacción', 'cost': '8.80'}]}
    assert client.post(path + '/diagnosis', headers=headers, json=payload).status_code == 503
    with database.SessionLocal() as db:
        assert db.get(WorkOrder, original['id']).status == 'activa'
        assert db.get(WorkOrderResolution, original['id']) is None
        assert db.get(WorkOrderPricing, original['id']) is None
        assert db.scalar(select(func.count()).select_from(WorkOrderConcept)) == 0
