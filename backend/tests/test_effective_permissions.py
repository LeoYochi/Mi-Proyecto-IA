from io import BytesIO

import pytest
from alembic import command
from alembic.config import Config
from PIL import Image
from sqlalchemy import create_engine, inspect, select, text

from app import database
from app.models import Grant, Role, User
from app.security import ACCESS_ROLES, passwords
from conftest import authenticate, provision_code, signin


STAFF = {'admin', 'receptionist'}
ADMIN = {'admin'}
READERS = STAFF | {'advisor', 'technician'}
MISSING = 999
CLIENT = {'name': 'Ficha Sintética', 'email': 'ficha@example.com', 'phone': '5555555555'}
VEHICLE = {'plate': 'PRB123', 'brand': 'Honda', 'model': 'Civic', 'version': 'Base',
           'year': 2020, 'color': 'Azul', 'mileage': 0}
USER = {'name': 'Persona sintética', 'email': 'sintetica@example.com', 'role': 'client'}


def role_session(client, code):
    with database.SessionLocal.begin() as db:
        if code == 'custom':
            role = Role(id='c' * 32, workshop_id=1, name='Personalizado', normalized_name='personalizado')
            db.add(role)
            db.flush()
        else:
            role = db.scalar(select(Role).where(Role.workshop_id == 1, Role.system_code == code))
        db.add(User(id=100, workshop_id=1, name='Persona sintética', email='u100@example.com',
                    role=role.id, password_hash=passwords.hash('Clave123')))
    return role.id


@pytest.mark.parametrize('code', ['admin', 'receptionist', 'advisor', 'technician', 'client', 'custom', 'system'])
def test_default_permissions_preserve_previous_endpoint_matrix(client, code):
    role_session(client, code)
    login = authenticate(client, 'u100@example.com', provision_code(100))
    if code == 'system':
        assert login.status_code == 401
        return
    assert login.status_code == 200
    headers = {'Authorization': 'Bearer ' + login.json()['access_token']}
    assert client.get('/api/me', headers=headers).status_code == 200

    image = BytesIO()
    Image.new('RGB', (1, 1)).save(image, format='PNG')
    form = {'name': 'Taller sintético', 'rfc': 'ASN010101AB1', 'email': 'taller@example.com',
            'street_number': 'Calle 4', 'postal_code': '42800', 'state_id': '13',
            'municipality_id': '1', 'colony_id': '1'}
    cases = [
        ('GET', '/api/users', ADMIN, 200, {}),
        ('GET', f'/api/users/{MISSING}', ADMIN, 404, {}),
        ('POST', '/api/users', ADMIN, 201, {'json': {**USER, 'password': 'Clave123'}}),
        ('PUT', f'/api/users/{MISSING}', ADMIN, 404, {'json': USER}),
        ('GET', '/api/roles', ADMIN, 200, {}),
        ('POST', '/api/roles', ADMIN, 201, {'json': {'name': 'Rol sintético'}}),
        ('GET', '/api/roles/no-existe', ADMIN, 404, {}),
        ('PUT', '/api/roles/no-existe', ADMIN, 404, {'json': {'name': 'Rol sintético'}}),
        ('DELETE', '/api/roles/no-existe', ADMIN, 404, {}),
        ('PUT', '/api/roles/no-existe/permissions', ADMIN, 422, {'json': {'permissions': []}}),
        ('GET', '/api/codigos-postales/42800', STAFF, 404, {}),
        ('GET', '/api/talleres', STAFF, 200, {}),
        ('GET', f'/api/talleres/{MISSING}', STAFF, 404, {}),
        ('POST', '/api/talleres', STAFF, 422, {'data': form, 'files': {'photo': ('foto.png', image.getvalue(), 'image/png')}}),
        ('PUT', f'/api/talleres/{MISSING}', STAFF, 404, {'data': form}),
        ('POST', f'/api/talleres/{MISSING}/desactivar', STAFF, 404, {}),
        ('POST', f'/api/talleres/{MISSING}/reactivar', STAFF, 404, {}),
        ('GET', f'/api/talleres/{MISSING}/foto', STAFF, 404, {}),
        ('GET', '/api/clients', STAFF, 200, {}),
        ('POST', '/api/clients', STAFF, 201, {'json': CLIENT}),
        ('POST', '/api/clients/duplicates', STAFF, 200, {'json': CLIENT}),
        ('GET', f'/api/clients/{MISSING}', STAFF, 404, {}),
        ('PUT', f'/api/clients/{MISSING}', STAFF, 404, {'json': CLIENT}),
        ('PATCH', f'/api/clients/{MISSING}/status', STAFF, 404, {'json': {'status': 'suspendido'}}),
        ('POST', f'/api/clients/{MISSING}/desactivar', ADMIN, 404, {}),
        ('GET', '/api/vehicles', READERS, 200, {}),
        ('GET', f'/api/vehicles/{MISSING}', READERS, 404, {}),
        ('GET', f'/api/vehicles/{MISSING}/photo', READERS, 404, {}),
        ('GET', f'/api/vehicles/{MISSING}/client', READERS, 404, {}),
        ('GET', f'/api/vehicles/{MISSING}/ownership-history', READERS, 404, {}),
        ('GET', f'/api/vehicles/{MISSING}/summary', READERS, 404, {}),
        ('GET', f'/api/clients/{MISSING}/vehicles', READERS, 404, {}),
        ('POST', '/api/vehicles', STAFF, 404, {'json': {**VEHICLE, 'vin': '1HGCM82633A004352', 'client_id': MISSING}}),
        ('POST', f'/api/clients/{MISSING}/vehicles', STAFF, 404, {'json': {**VEHICLE, 'vin': '1HGCM82633A004352'}}),
        ('PUT', f'/api/vehicles/{MISSING}', STAFF, 404, {'json': VEHICLE}),
        ('POST', f'/api/vehicles/{MISSING}/owner', STAFF, 404, {'json': {'client_id': MISSING}}),
        ('POST', f'/api/vehicles/{MISSING}/desactivar', ADMIN, 404, {}),
        ('GET', '/api/me/vehicles', {'client'}, 200, {}),
    ]
    for method, path, allowed, expected, request in cases:
        response = client.request(method, path, headers=headers, **request)
        assert response.status_code == (expected if code in allowed else 403), (code, method, path, response.text)


@pytest.mark.parametrize(('role', 'permission', 'method', 'path', 'payload', 'expected'), [
    ('receptionist', 'clients.read', 'GET', '/api/clients', None, 200),
    ('receptionist', 'clients.write', 'POST', '/api/clients/duplicates', CLIENT, 200),
    ('technician', 'vehicles.read', 'GET', '/api/vehicles', None, 200),
    ('advisor', 'vehicles.read', 'GET', '/api/vehicles', None, 200),
    ('receptionist', 'vehicles.write', 'PUT', f'/api/vehicles/{MISSING}', VEHICLE, 404),
    ('client', 'vehicles.own', 'GET', '/api/me/vehicles', None, 200),
    ('receptionist', 'workshops.read', 'GET', '/api/talleres', None, 200),
    ('receptionist', 'workshops.write', 'POST', f'/api/talleres/{MISSING}/desactivar', None, 404),
    ('receptionist', 'workshops.reactivate', 'POST', f'/api/talleres/{MISSING}/reactivar', None, 404),
])
def test_removing_permission_blocks_existing_session(client, role, permission, method, path, payload, expected):
    role_id = role_session(client, role)
    actor = signin(client, 100)
    admin = signin(client)
    assert client.request(method, path, headers=actor, json=payload).status_code == expected
    catalog = client.get('/api/roles', headers=admin).json()['roles']
    assigned = next(item['permissions'] for item in catalog if item['id'] == role_id)
    update_path = f'/api/roles/{role_id}/permissions'
    assert client.put(update_path, headers=admin, json={'permissions': [
        value for value in assigned if value != permission
    ]}).status_code == 200
    assert client.request(method, path, headers=actor, json=payload).status_code == 403
    assert client.put(update_path, headers=admin, json={'permissions': assigned}).status_code == 200
    assert client.request(method, path, headers=actor, json=payload).status_code == expected


def test_legacy_grants_cannot_expand_role_and_other_tenant_cannot_edit(client):
    role_id = role_session(client, 'advisor')
    own_admin = signin(client)
    advisor = signin(client, 100)
    with database.SessionLocal.begin() as db:
        db.add(Grant(workshop_id=1, role=role_id, permission='clients.read'))
        foreign_role = db.scalar(select(Role.id).where(Role.workshop_id == 2, Role.system_code == 'advisor'))
    assert client.get('/api/clients', headers=advisor).status_code == 403
    path = f'/api/roles/{role_id}/permissions'
    assert client.put(path, headers=own_admin, json={'permissions': ['clients.read']}).status_code == 422
    assert foreign_role != role_id
    foreign_response = client.put(f'/api/roles/{foreign_role}/permissions', headers=own_admin, json={'permissions': []})
    assert foreign_response.status_code == 422
    assert client.get('/api/vehicles', headers=advisor).status_code == 200


def test_administrator_permissions_remain_fixed(client):
    admin = signin(client)
    assert client.put('/api/roles/admin/permissions', headers=admin, json={'permissions': []}).status_code == 409
    assert client.get('/api/roles', headers=admin).status_code == 200


def verify_permission_migration(connection):
    config = Config('alembic.ini')
    config.attributes['connection'] = connection
    command.upgrade(config, '0010_client_email_verification')
    connection.execute(text("INSERT INTO workshops (id, name, slug, status, created_at) "
                            "VALUES (81, 'Legado', 'legado-s03', 'activo', CURRENT_TIMESTAMP)"))
    for code in ('admin', 'receptionist', 'advisor', 'technician', 'client', 'system'):
        connection.execute(text("INSERT INTO roles (id, workshop_id, name, normalized_name, system_code, status) "
                                "VALUES (:code, 81, :code, :code, :code, 'activo')"), {'code': code})
    connection.execute(text("INSERT INTO role_permissions (workshop_id, role, permission) VALUES "
                            "(81, 'advisor', 'clients.read'), (81, 'receptionist', 'clients.read')"))
    snapshot = connection.execute(text("SELECT role, permission FROM role_permissions ORDER BY role, permission")).all()
    command.upgrade(config, '0011_effective_role_permissions')
    effective = {
        (role, permission)
        for role, permission in connection.execute(text("SELECT role, permission FROM role_permissions"))
        if role in ACCESS_ROLES.get(permission, ())
    }
    assert effective == {(role, permission) for permission, roles in ACCESS_ROLES.items() for role in roles}
    assert connection.execute(text("SELECT s03_backfilled FROM role_permissions "
                                   "WHERE role='technician' AND permission='vehicles.read'")).scalar_one()
    assert not connection.execute(text("SELECT s03_backfilled FROM role_permissions "
                                       "WHERE role='receptionist' AND permission='clients.read'")).scalar_one()
    command.downgrade(config, '0010_client_email_verification')
    assert 's03_backfilled' not in {c['name'] for c in inspect(connection).get_columns('role_permissions')}
    assert connection.execute(text("SELECT role, permission FROM role_permissions ORDER BY role, permission")).all() == snapshot


def test_permission_migration_preserves_and_restores_legacy_grants():
    engine = create_engine('sqlite://')
    with engine.begin() as connection:
        verify_permission_migration(connection)
    engine.dispose()
