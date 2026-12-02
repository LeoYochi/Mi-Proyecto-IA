import json
import logging
from datetime import timedelta

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import SQLAlchemyError

from app import database, main
from app.models import Audit, Client, RateBucket
from app.security import digest
from app.validation import client_match_keys
from conftest import signin
from test_cv_history import setup_vehicle
from test_m02 import customer, vehicle_for


VEHICLE = {'brand': 'Honda', 'model': 'Civic', 'version': 'Base', 'year': 2020, 'color': 'Azul', 'mileage': 0}
CONTACT = {'name': '  JUAN   Perez ', 'email': 'juan@example.com', 'phone': '555-1234'}
CONFLICT = 'No se pudo guardar el vehículo por un conflicto de unicidad'


def test_duplicate_vehicle_details_respect_workshop_and_exclude_edited_vehicle(client):
    admin, first, _, vehicle = setup_vehicle(client)
    other = signin(client, 3, 'dos')
    foreign_client = customer(client, other, 'Cliente externo')
    foreign = vehicle_for(client, other, foreign_client['id'], '2HGCM82633A004352', 'DEF456')
    assert client.put(f"/api/vehicles/{vehicle['id']}", headers=admin, json={
        **VEHICLE, 'plate': vehicle['plate'],
    }).status_code == 200
    response = client.put(f"/api/vehicles/{vehicle['id']}", headers=admin, json={
        **VEHICLE, 'plate': foreign['plate'],
    })
    assert response.status_code == 409
    assert response.json()['detail'] == {'code': 'duplicate_vehicle', 'fields': {}, 'message': CONFLICT}
    path = f"/api/clients/{first['id']}/vehicles"
    conflict = client.post(path, headers=admin, json={**VEHICLE, 'vin': vehicle['vin'], 'plate': foreign['plate']})
    assert conflict.status_code == 409
    assert set(conflict.json()['detail']['fields']) == {'vin'}
    local = vehicle_for(client, admin, first['id'], '3HGCM82633A004352', 'XYZ456')
    conflict = client.put(f"/api/vehicles/{vehicle['id']}", headers=admin, json={**VEHICLE, 'plate': local['plate']})
    assert conflict.json()['detail']['field'] == 'plate'


def test_relationship_pages_bound_items_and_keep_access_scoped(client):
    admin, first, second, vehicle = setup_vehicle(client)
    other = signin(client, 3, 'dos')
    vid, cid = vehicle['id'], first['id']
    second_vehicle = vehicle_for(client, admin, cid, '2HGCM82633A004352', 'DEF456')
    assert client.post(f'/api/vehicles/{vid}/owner', headers=admin, json={'client_id': second['id']}).status_code == 200
    assert client.post(f'/api/vehicles/{vid}/owner', headers=admin, json={'client_id': cid}).status_code == 200
    history = f'/api/vehicles/{vid}/ownership-history'
    related = f'/api/clients/{cid}/vehicles'
    page1 = client.get(history, params={'page': 1, 'size': 1}, headers=admin).json()
    page2 = client.get(history, params={'page': 2, 'size': 1}, headers=admin).json()
    assert (page1['total'], page1['page'], page2['page']) == (3, 1, 2)
    assert len(page1['items']) == len(page2['items']) == 1
    assert page1['items'][0]['id'] != page2['items'][0]['id']
    relations = client.get(related, params={'history': True, 'size': 1}, headers=admin).json()
    assert relations['total'] == 3 and len(relations['items']) == 1
    assert client.get(related, params={'size': 101}, headers=admin).status_code == 422
    assert client.get(history, params={'page': 10001}, headers=admin).status_code == 422
    assert client.get(related, headers=other).status_code == 404
    detail = client.get(f'/api/clients/{cid}', params={'vehicle_size': 1, 'vehicle_page': 2}, headers=admin).json()
    assert detail['vehicle_total'] == 2 and len(detail['vehicles']) == 1
    assert detail['vehicles'][0]['id'] != second_vehicle['id']


def test_duplicate_search_uses_synced_keys_and_caps_and_limits_calls(client):
    admin, first, _, _ = setup_vehicle(client)
    other = signin(client, 3, 'dos')
    with database.SessionLocal.begin() as db:
        db.add_all([Client(workshop_id=1, name='Juan Perez', email='juan@example.com', phone='5551234')
                    for _ in range(101)])
    path = '/api/clients/duplicates'
    matches = client.post(path, headers=admin, json=CONTACT).json()
    assert matches['matches_truncated'] and len(matches['matches']) == 100
    assert set(matches['matches'][0]['reasons']) == {'nombre', 'email', 'teléfono'}
    changed = {'name': 'Ficha Actualizada', 'email': 'actualizada@example.com', 'phone': '5557654321'}
    assert client.put(f"/api/clients/{first['id']}", headers=admin, json=changed).status_code == 200
    assert [item['id'] for item in client.post(path, headers=admin, json=changed).json()['matches']] == [first['id']]
    with database.SessionLocal.begin() as db:
        bucket = db.get(RateBucket, digest('m02.duplicates:1:1'))
        bucket.hits = 60
        bucket.expires_at = main.now() + timedelta(minutes=1)
    assert client.post(path, headers=admin, json=CONTACT).status_code == 429
    assert client.post('/api/clients', headers=admin, json=changed).status_code == 429
    assert client.post(path, headers=other, json=CONTACT).json()['matches'] == []


@pytest.mark.parametrize(('scope', 'suffix'), [
    ('m02.lookup', '/api/vehicles'),
    ('m02.relationships', '/api/vehicles/999/ownership-history'),
])
def test_costly_read_quota_is_independent_per_tenant_and_actor(client, scope, suffix):
    own = signin(client)
    other = signin(client, 3, 'dos')
    with database.SessionLocal.begin() as db:
        db.add(RateBucket(key=digest(f'{scope}:1:1'), hits=180, expires_at=main.now()+timedelta(minutes=1)))
    assert client.get(suffix, headers=own).status_code == 429
    assert client.get(suffix, headers=other).status_code == (200 if scope == 'm02.lookup' else 404)


@pytest.mark.parametrize(('action', 'expected'), [('http.rejected.404', 404), ('vehicles.read', 503)])
def test_failed_audit_has_structured_correlation_without_raw_error(client, caplog, action, expected):
    headers = signin(client)

    def fail(mapper, connection, audit):
        if audit.action == action:
            raise SQLAlchemyError('contenido-sintetico-que-no-debe-aparecer')

    event.listen(Audit, 'before_insert', fail)
    try:
        with caplog.at_level(logging.ERROR, logger='taller.audit'):
            path = '/api/vehicles/999' if expected == 404 else '/api/vehicles'
            response = client.get(path, headers=headers)
    finally:
        event.remove(Audit, 'before_insert', fail)
    assert response.status_code == expected
    records = [record for record in caplog.records if record.name == 'taller.audit']
    assert len(records) == 1
    assert records[0].event == 'audit_write_failed'
    assert records[0].correlation_id == response.headers['X-Request-ID']
    assert records[0].audit_actions == [action]
    assert json.loads(records[0].getMessage())['correlation_id'] == response.headers['X-Request-ID']
    assert 'contenido-sintetico' not in caplog.text


def verify_duplicate_migration(connection):
    config = Config('alembic.ini')
    config.attributes['connection'] = connection
    command.upgrade(config, '0011_effective_role_permissions')
    connection.execute(text("INSERT INTO workshops (id,name,slug,status,created_at) "
                            "VALUES (82,'Datos de prueba','migracion-s13','activo',CURRENT_TIMESTAMP)"))
    connection.execute(text("INSERT INTO clients (id,workshop_id,name,email,phone,status,created_at) "
                            "VALUES (82,82,'Juan  Perez','JUAN@example.com','555-1234','activo',CURRENT_TIMESTAMP)"))
    command.upgrade(config, '0012_client_duplicate_keys')
    row = connection.execute(text("SELECT name_key,email_key,phone_key FROM clients WHERE id=82")).one()
    assert tuple(row) == client_match_keys('JUAN Perez', 'juan@example.com', '5551234')
    indexes = {tuple(index['column_names']) for index in inspect(connection).get_indexes('clients')}
    assert {('workshop_id', key) for key in ('name_key', 'email_key', 'phone_key')} <= indexes
    command.downgrade(config, '0011_effective_role_permissions')
    assert connection.scalar(text('SELECT phone FROM clients WHERE id=82')) == '555-1234'
    assert 'phone_key' not in {column['name'] for column in inspect(connection).get_columns('clients')}


def test_duplicate_key_migration_preserves_legacy_values():
    engine = create_engine('sqlite://')
    with engine.begin() as connection:
        verify_duplicate_migration(connection)
    engine.dispose()
    assert not logging.getLogger('taller.audit').disabled
