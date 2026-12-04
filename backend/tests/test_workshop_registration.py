from io import BytesIO

import pytest
from fastapi import HTTPException
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import database, main
from app.config import settings
from app.models import Audit, Colony, Grant, Municipality, PendingWorkshopRegistration, PostalCode, Role, State, User, Workshop
from app.security import DEFAULTS, ROLES, passwords
from conftest import authenticate, provision_code, signin


PATH = '/api/auth/register/workshop'
ORIGIN = 'http://localhost:5173'
FORM = {
    'account_name': 'Ana Reyes', 'account_email': 'ana@example.com',
    'password': 'Clave123', 'password_confirmation': 'Clave123',
    'name': 'Servicio Norte', 'rfc': 'asn010101ab1', 'email': 'taller@example.com',
    'street_number': 'Calle 4', 'postal_code': '42800', 'state_id': '13',
    'municipality_id': '1', 'colony_id': '1',
}


@pytest.fixture
def signup(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, 'upload_dir', tmp_path)
    messages = []
    monkeypatch.setattr(main, 'send_auth_mail', lambda *args: messages.append(args))
    with database.SessionLocal.begin() as db:
        db.add(State(id='13', name='Hidalgo'))
        db.flush()
        db.add(Municipality(id=1, state_id='13', code='076', name='Tula'))
        db.add(PostalCode(code='42800'))
        db.flush()
        db.add(Colony(id=1, postal_code='42800', municipality_id=1, source_id='1', name='Centro'))

    def send(changes=None, photo=None):
        token = client.get('/api/auth/register/csrf').json()['csrf_token']
        fields = {key: (None, value) for key, value in (FORM | (changes or {})).items()}
        if photo:
            fields['photo'] = photo
        return client.post(PATH, files=fields, headers={'Origin': ORIGIN, 'X-CSRF-Token': token})
    def confirm(password=FORM['password'], message_index=-1):
        email, _, body = messages[message_index]
        link, token = body.rsplit('#token=', 1)
        assert link.endswith('/confirmar-correo-taller')
        assert email == FORM['account_email']
        return client.post('/api/auth/confirm-workshop-email', json={
            'token': token, 'password': password, 'password_confirmation': password,
        })

    send.confirm = confirm
    return send


def image_file():
    buffer = BytesIO()
    Image.new('RGB', (10, 10)).save(buffer, format='PNG')
    return 'taller.png', buffer.getvalue(), 'image/png'


@pytest.mark.parametrize('with_photo', [True, False])
def test_workshop_signup_creates_admin_roles_and_allows_login(client, signup, with_photo):
    postal = client.get('/api/auth/register/postal/42800')
    assert postal.json()['colonias'] == [{'id': 1, 'nombre': 'Centro', 'municipio_id': 1, 'estado_id': '13'}]
    result = signup(photo=image_file() if with_photo else None)
    assert result.status_code == 201, result.text
    credentials = {
        'email': FORM['account_email'], 'password': 'Nueva123', 'workshop_rfc': 'ASN010101AB1',
    }
    assert client.post('/api/auth/login', json={'email': credentials['email'], 'password': credentials['password']}).status_code == 401
    with database.SessionLocal() as db:
        assert db.scalar(select(Workshop).where(Workshop.rfc == credentials['workshop_rfc'])) is None
        assert db.scalar(select(User).where(User.email == credentials['email'])) is None
        pending = db.scalar(select(PendingWorkshopRegistration))
        assert pending.account_email == credentials['email']
        assert 'password' not in pending.workshop_data
    assert signup.confirm('Nueva123').status_code == 200
    assert signup.confirm().status_code == 400
    assert authenticate(client, credentials['email'], '123456', credentials['password']).status_code == 401
    with database.SessionLocal() as db:
        user_id = db.scalar(select(User.id).join(Workshop, Workshop.id == User.workshop_id).where(
            Workshop.rfc == credentials['workshop_rfc'], User.email == credentials['email'],
        ))
    login = authenticate(client, credentials['email'], provision_code(user_id), credentials['password'])
    assert login.status_code == 200
    user = login.json()['user']
    assert user['role'] == 'admin'
    headers = {'Authorization': 'Bearer ' + login.json()['access_token']}
    items = client.get('/api/talleres', headers=headers).json()['items']
    assert [(item['name'], item['rfc'], item['status']) for item in items] == [
        ('Servicio Norte', 'ASN010101AB1', 'activo'),
    ]
    if with_photo:
        assert client.get(items[0]['photo_url'], headers=headers).headers['content-type'] == 'image/png'
    else:
        assert items[0]['photo_url'] is None
    with database.SessionLocal() as db:
        workshop = db.get(Workshop, user['workshop_id'])
        assert workshop.created_by == user['id']
        roles = db.scalars(select(Role).where(Role.workshop_id == workshop.id)).all()
        assert {role.system_code for role in roles} == set(ROLES)
        for role in roles:
            grants = db.scalars(select(Grant.permission).where(Grant.workshop_id == workshop.id,
                                                                Grant.role == role.id))
            assert set(grants) == set(DEFAULTS[role.system_code])
        assert db.scalar(select(Audit.id).where(Audit.actor_id == user['id'],
                                               Audit.action == 'workshop.registration.created'))


@pytest.mark.parametrize('origin', ['publico', 'interno'])
def test_new_workshop_staff_can_work_without_configuring_permissions(client, signup, origin):
    if origin == 'publico':
        assert signup().status_code == 201
        assert signup.confirm().status_code == 200
    else:
        workshop_fields = {key: value for key, value in FORM.items()
                           if key not in {'account_name', 'account_email', 'password', 'password_confirmation'}}
        created = client.post('/api/talleres', headers=signin(client), data=workshop_fields,
                              files={'photo': image_file()})
        assert created.status_code == 201
        # El alta interna registra el taller, y el fixture representa su primer
        # administrador. Las concesiones siguen siendo las sembradas por el alta.
        with database.SessionLocal.begin() as db:
            workshop_id = created.json()['id']
            admin_role = db.scalar(select(Role).where(Role.workshop_id == workshop_id, Role.system_code == 'admin'))
            db.add(User(workshop_id=workshop_id, name=FORM['account_name'], email=FORM['account_email'],
                        role=admin_role.id, password_hash=passwords.hash(FORM['password'])))

    def login(email):
        with database.SessionLocal() as db:
            user_id = db.scalar(select(User.id).join(Workshop, Workshop.id == User.workshop_id).where(
                Workshop.rfc == 'ASN010101AB1', User.email == email,
            ))
        response = authenticate(client, email, provision_code(user_id), FORM['password'])
        assert response.status_code == 200
        return {'Authorization': 'Bearer ' + response.json()['access_token']}

    admin = login(FORM['account_email'])
    catalog = client.get('/api/roles', headers=admin).json()['roles']
    assert {row['system_code']: set(row['permissions']) for row in catalog} == {
        role: set(permissions) for role, permissions in DEFAULTS.items()
    }
    staff = {}
    for role in ('receptionist', 'advisor', 'technician', 'client'):
        email = f'{role}@example.com'
        created = client.post('/api/users', headers=admin, json={
            'name': f'Usuario {role}', 'email': email, 'role': role, 'password': FORM['password'],
        })
        assert created.status_code == 201
        staff[role] = login(email)

    reception = staff['receptionist']
    new_client = client.post('/api/clients', headers=reception, json={
        'name': 'Cliente de prueba', 'email': 'ficha@example.com', 'phone': '5551234567',
    })
    assert new_client.status_code == 201
    new_vehicle = client.post(f"/api/clients/{new_client.json()['id']}/vehicles", headers=reception, json={
        'vin': '1HGCM82633A004352', 'plate': 'TEST123', 'brand': 'Honda', 'model': 'Civic',
        'version': 'Base', 'color': 'Azul', 'year': 2020, 'mileage': 0,
    })
    assert new_vehicle.status_code == 201
    vid = new_vehicle.json()['id']
    for role in ('advisor', 'technician'):
        assert client.get(f'/api/vehicles/{vid}/summary', headers=staff[role]).status_code == 200
        assert client.get('/api/clients', headers=staff[role]).status_code == 403
    assert client.get('/api/me/vehicles', headers=staff['client']).status_code == 200


@pytest.mark.parametrize(('duplicate', 'value', 'label'), [
    ('rfc', 'asn010101ab1', 'RFC'), ('name', '  SERVICIO   NORTE ', 'nombre'),
    ('email', 'TALLER@example.com', 'correo de contacto'),
    ('account_email', 'ANA@example.com', 'correo electrónico'),
])
def test_workshop_signup_rejects_duplicates(signup, duplicate, value, label):
    assert signup().status_code == 201
    distinct = {'rfc': 'OTR010101AB1', 'name': 'Otro taller', 'email': 'otro@example.com',
                'account_email': 'otra@example.com'}
    result = signup(distinct | {duplicate: value})
    assert result.status_code == 409
    assert label in result.json()['detail']


def test_expired_workshop_signup_releases_email_rfc_and_photo(signup, monkeypatch, tmp_path):
    assert signup(photo=image_file()).status_code == 201
    assert len(list(tmp_path.iterdir())) == 1
    moment = main.now() + main.VERIFICATION_LIFETIME
    monkeypatch.setattr(main, 'now', lambda: moment)
    assert signup.confirm().status_code == 400
    assert signup().status_code == 201
    assert list(tmp_path.iterdir()) == []
    assert signup.confirm(message_index=0).status_code == 400
    assert signup.confirm().status_code == 200


def test_failed_workshop_activation_leaves_reservation_available_for_retry(signup, monkeypatch):
    assert signup().status_code == 201
    with monkeypatch.context() as overrides:
        def fail_roles(db, workshop_id):
            raise HTTPException(503, 'Fallo simulado al crear roles')
        overrides.setattr(main, 'ensure_base_roles', fail_roles)
        assert signup.confirm().status_code == 503
    with database.SessionLocal() as db:
        assert db.scalar(select(PendingWorkshopRegistration.account_email)) == FORM['account_email']
        assert db.scalar(select(Workshop.id).where(Workshop.rfc == 'ASN010101AB1')) is None
    assert signup.confirm().status_code == 200


def test_workshop_signup_rolls_back_database_and_photo(signup, monkeypatch, tmp_path):
    written = []
    write_photo = main.write_photo
    commit = Session.commit

    def store_photo(*args):
        path = write_photo(*args)
        written.append(path)
        return path

    def fail_workshop_commit(session):
        if written and written[0].exists():
            raise HTTPException(503, 'Fallo simulado después de guardar la foto')
        return commit(session)

    def counts():
        with database.SessionLocal() as db:
            return [db.scalar(select(func.count()).select_from(model))
                    for model in (Workshop, User, Role, Grant)]

    before = counts()
    monkeypatch.setattr(main, 'write_photo', store_photo)
    monkeypatch.setattr(Session, 'commit', fail_workshop_commit)
    assert signup(photo=image_file()).status_code == 503
    assert written and list(tmp_path.iterdir()) == []
    assert counts() == before
    with database.SessionLocal() as db:
        assert not db.scalar(select(Audit.id).where(Audit.action == 'workshop.registration.created'))


def test_workshop_signup_rejects_invalid_data_and_csrf(client, signup):
    assert client.post(PATH).status_code == 403
    for changes in ({'password': 'MuyLarga9'}, {'role': 'system'}, {'municipality_id': '2'}):
        assert signup(changes).status_code == 422
    assert signup(photo=('taller.png', b'invalido', 'image/png')).status_code == 422
