from datetime import timedelta

import pytest
from sqlalchemy import select
from app import database, main
from app.models import Audit, Client, ClientEmailVerification, User, Workshop
from app.security import digest
from conftest import authenticate, provision_code, signin


RFC = 'ASL010101AB1'
OTHER_RFC = 'OTR010101AB1'
ORIGIN = 'http://localhost:5173'
REGISTRATION = '/api/auth/register'
REGISTRATION_DATA = {
    'name': 'Juan Pérez', 'email': 'juan@example.com', 'password': 'Clave123',
    'password_confirmation': 'Clave123', 'workshop_rfc': RFC,
}


@pytest.fixture
def registration(client):
    with database.SessionLocal.begin() as db:
        db.get(Workshop, 1).rfc = RFC
        db.get(Workshop, 2).rfc = OTHER_RFC

    def register(**changes):
        token = client.get(f'{REGISTRATION}/csrf').json()['csrf_token']
        return client.post(REGISTRATION, json={**REGISTRATION_DATA, **changes},
                           headers={'Origin': ORIGIN, 'X-CSRF-Token': token})
    return register


def add_customer(workshop_id=2, **changes):
    values = {'name': 'Juan Pérez', 'email': 'juan@example.com', 'phone': '5551234567',
              'status': 'activo'}
    with database.SessionLocal.begin() as db:
        customer = Client(workshop_id=workshop_id, **(values | changes))
        db.add(customer)
        db.flush()
        return customer.id


def test_register_links_client_only_after_email_confirmation(client, registration, monkeypatch):
    messages = []
    monkeypatch.setattr(main, 'send_auth_mail', lambda *args: messages.append(args))
    customer_id = add_customer()
    add_customer(workshop_id=1)
    admin = signin(client, 3, 'dos')
    vehicle = client.post(f'/api/clients/{customer_id}/vehicles', headers=admin, json={
        'vin': '1HGCM82633A004352', 'plate': 'ABC123', 'brand': 'Honda', 'model': 'Civic',
        'year': 2020, 'version': 'Base', 'color': 'Azul', 'mileage': 0,
    })
    assert vehicle.status_code == 201
    result = registration(workshop_rfc=OTHER_RFC.lower(), name='  JUAN   PÉREZ ')
    assert result.status_code == 201, result.text
    credentials = {
        'email': 'juan@example.com', 'password': 'Nueva123',
    }
    assert client.post('/api/auth/login', json=credentials).status_code == 401
    assert client.get('/api/me/vehicles').status_code == 401
    with database.SessionLocal() as db:
        assert db.get(Client, customer_id).user_id is None
        pending = db.scalar(select(ClientEmailVerification))
        assert (pending.workshop_id, pending.client_id, pending.used) == (2, customer_id, False)
        assert not db.get(User, pending.user_id).active
        stored_token_hash = pending.token_hash
    assert len(messages) == 1 and messages[0][0] == credentials['email']
    link = messages[0][2]
    assert '/confirmar-correo#token=' in link
    secret = link.rsplit('#token=', 1)[1]
    assert digest(secret) == stored_token_hash
    confirmation = {'token': secret, 'password': 'Nueva123', 'password_confirmation': 'Nueva123'}
    assert client.post('/api/auth/confirm-client-email', json=confirmation).status_code == 200
    assert client.post('/api/auth/confirm-client-email', json=confirmation).status_code == 400
    assert authenticate(client, credentials['email'], '123456', credentials['password']).status_code == 401
    login = authenticate(client, credentials['email'], provision_code(pending.user_id), confirmation['password'])
    assert login.status_code == 200
    user = login.json()['user']
    assert (user['role'], user['workshop_id']) == ('client', 2)
    with database.SessionLocal() as db:
        assert db.get(Client, customer_id).user_id == user['id']
        audit = db.scalar(select(Audit).where(Audit.action == 'client.registration.created'))
        assert (audit.actor_id, audit.workshop_id, audit.target) == (user['id'], 2, str(customer_id))
    response = client.get('/api/me/vehicles', headers={
        'Authorization': 'Bearer ' + login.json()['access_token'],
    })
    assert [item['id'] for item in response.json()['items']] == [vehicle.json()['id']]


def test_email_confirmation_rejects_expired_token_and_changed_client_email(client, registration, monkeypatch):
    tokens = []
    monkeypatch.setattr(main, 'mail_client_verification', lambda email, token: tokens.append(token))
    customer_id = add_customer()
    assert registration(workshop_rfc=OTHER_RFC).status_code == 201
    moment = main.now()
    monkeypatch.setattr(main, 'now', lambda: moment + timedelta(minutes=21))
    data = {'token': tokens[0], 'password': 'Nueva123', 'password_confirmation': 'Nueva123'}
    assert client.post('/api/auth/confirm-client-email', json=data).status_code == 400
    assert registration(workshop_rfc=OTHER_RFC).status_code == 201
    assert len(tokens) == 2
    with database.SessionLocal.begin() as db:
        db.get(Client, customer_id).email = 'otro@example.com'
    assert client.post('/api/auth/confirm-client-email', json={**data, 'token': tokens[1]}).status_code == 400
    with database.SessionLocal() as db:
        assert db.get(Client, customer_id).user_id is None


@pytest.mark.parametrize('confirmed_link', [0, 1])
def test_resend_preserves_both_client_links_until_confirmation(client, registration, monkeypatch, confirmed_link):
    tokens = []
    monkeypatch.setattr(main, 'mail_client_verification', lambda email, token: tokens.append(token))
    add_customer()
    start = main.now()
    moment = start
    monkeypatch.setattr(main, 'now', lambda: moment)
    for offset, expected in ((0, 1), (1, 1), (2, 2), (3, 2)):
        moment = start + timedelta(minutes=offset)
        assert registration(workshop_rfc=OTHER_RFC).status_code == 201
        assert len(tokens) == expected
    data = {'password': 'Nueva123', 'password_confirmation': 'Nueva123'}
    url = '/api/auth/confirm-client-email'
    assert client.post(url, json=data | {'token': tokens[confirmed_link]}).status_code == 200
    for token in tokens:
        assert client.post(url, json=data | {'token': token}).status_code == 400


@pytest.mark.parametrize('case', ['missing', 'linked', 'inactive_workshop', 'inactive_client',
                                  'name_mismatch', 'email_mismatch', 'unknown_workshop', 'ambiguous'])
def test_registration_rejects_with_generic_message(client, registration, case):
    if case not in {'missing', 'linked'}:
        add_customer(status='inactivo' if case == 'inactive_client' else 'activo')
    if case == 'linked':
        add_customer(workshop_id=1, user_id=2)
    if case == 'inactive_workshop':
        with database.SessionLocal.begin() as db:
            db.get(Workshop, 2).status = 'inactivo'
    if case == 'ambiguous':
        add_customer()
    result = registration(
        workshop_rfc={'linked': RFC, 'unknown_workshop': 'ZZZ010101AB1'}.get(case, OTHER_RFC),
        name='Otra Persona' if case == 'name_mismatch' else REGISTRATION_DATA['name'],
        email='otro@example.com' if case == 'email_mismatch' else REGISTRATION_DATA['email'],
    )
    assert result.status_code == 400
    assert result.json() == {'detail': 'No fue posible crear la cuenta. Revisa tus datos e intenta de nuevo.'}
    with database.SessionLocal() as db:
        assert db.scalar(select(Audit).where(Audit.action == 'client.registration.rejected'))


@pytest.mark.parametrize(('changes', 'field'), [
    ({'password': 'Clave1234'}, 'password'),
    ({'password_confirmation': 'Distinta'}, 'password_confirmation'),
    ({'role': 'admin'}, None),
])
def test_registration_validates_fields_without_echoing_secrets(client, registration, changes, field):
    customer_id = add_customer()
    result = registration(workshop_rfc=OTHER_RFC, **changes)
    assert result.status_code == 422
    assert 'Clave123' not in result.text
    assert set(result.json()['detail']['fields']) == ({field} if field else set())
    with database.SessionLocal() as db:
        assert db.get(Client, customer_id).user_id is None


def test_registration_checks_csrf_origin_and_limits_attempts(client, registration):
    token = client.get(f'{REGISTRATION}/csrf').json()['csrf_token']
    assert client.post(REGISTRATION, json=REGISTRATION_DATA, headers={
        'Origin': 'http://other.example', 'X-CSRF-Token': token,
    }).status_code == 403
    assert client.post(REGISTRATION, json=REGISTRATION_DATA, headers={
        'Origin': ORIGIN, 'X-CSRF-Token': 'incorrecto',
    }).status_code == 403
    for _ in range(8):
        assert registration().status_code == 400
    assert registration().status_code == 429
