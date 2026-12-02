from io import BytesIO
from PIL import Image
from sqlalchemy import select
from app import database
from app.models import State, Municipality, PostalCode, Colony, Role, Workshop, Audit
from conftest import signin


def test_reactivate_workshop_enforces_scope_and_audits_transition(client):
    with database.SessionLocal.begin() as db:
        workshop = db.get(Workshop, 2)
        workshop.registered_by_workshop_id = 1
        workshop.status = 'inactivo'
    admin = signin(client)
    other = signin(client, 3, 'dos')
    with database.SessionLocal.begin() as db:
        db.add(Workshop(id=3, slug='tres', name='Tres', status='inactivo'))
    assert client.post('/api/talleres/3/reactivar', headers=admin).status_code == 404
    assert client.post('/api/talleres/1/reactivar', headers=other).status_code == 404
    path = '/api/talleres/2/reactivar'
    assert client.post(path, headers=signin(client, 2)).status_code == 403
    for _ in range(2):
        response = client.post(path, headers=admin)
        assert response.status_code == 200
        assert response.json()['status'] == 'activo'
    with database.SessionLocal() as db:
        events = db.scalars(select(Audit).where(Audit.action == 'workshop.reactivated')).all()
        assert len(events) == 1
        assert (events[0].actor_id, events[0].target) == (1, '2')


def test_roles_normalization_scope_and_soft_delete(client):
    headers = signin(client)
    first = client.post('/api/roles', headers=headers, json={'name': '  Supervisor   General ', 'description': 'Turno'})
    assert first.status_code == 201
    role = first.json()
    assert role['name'] == 'Supervisor General'
    assert client.post('/api/roles', headers=headers, json={'name': 'supervisor general'}).status_code == 409
    other = signin(client, 3, 'dos')
    assert client.get('/api/roles/'+role['id'], headers=other).status_code == 404
    assert client.post('/api/roles', headers=signin(client, 2), json={'name': 'No permitido'}).status_code == 403
    assert client.delete('/api/roles/'+role['id'], headers=headers).json()['status'] == 'inactivo'
    assert client.post('/api/roles', headers=headers, json={'name': 'SUPERVISOR GENERAL'}).status_code == 409
    assert client.delete('/api/roles/admin', headers=headers).status_code == 409


def test_workshop_validation_and_postal_lookup(client, monkeypatch, tmp_path):
    from app.config import settings
    monkeypatch.setattr(settings, 'upload_dir', tmp_path)
    with database.SessionLocal.begin() as db:
        db.add(State(id='13', name='Hidalgo')); db.flush()
        db.add(Municipality(id=1, state_id='13', code='076', name='Tula de Allende'))
        db.add(PostalCode(code='42800')); db.flush()
        db.add(Colony(id=1, postal_code='42800', municipality_id=1, source_id='1', name='Centro'))
    headers = signin(client)
    result = client.get('/api/codigos-postales/42800', headers=headers)
    assert result.status_code == 200
    assert result.json()['estado']['nombre'] == 'Hidalgo'
    assert client.get('/api/codigos-postales/1234', headers=headers).status_code == 422
    image = BytesIO(); Image.new('RGB', (10,10)).save(image, format='PNG')
    fields = dict(name='Auto Servicio Lopez', rfc='asl010101ab1', email='taller@example.com', street_number='Calle 1', postal_code='42800', state_id='13', municipality_id='1', colony_id='1')
    files = {'photo': ('foto.png', image.getvalue(), 'image/png')}
    response = client.post('/api/talleres', headers=headers, data=fields, files=files)
    assert response.status_code == 201, response.text
    assert response.json()['rfc'] == 'ASL010101AB1'
    photo_url = response.json()['photo_url']
    assert photo_url == f"/api/talleres/{response.json()['id']}/foto"
    photo = client.get(photo_url, headers=headers)
    assert photo.status_code == 200
    assert photo.headers['content-type'] == 'image/png'
    assert client.post('/api/talleres', headers=headers, data=fields, files=files).status_code == 409
    fields.update(name='Otro taller', rfc='otl010101ab1', email='otro@example.com')
    assert client.post('/api/talleres', headers=headers, data=fields, files={'photo': ('mal.png', b'no es foto', 'image/png')}).status_code == 422
    fields['rfc'] = 'INVALIDO'
    assert client.post('/api/talleres', headers=headers, data=fields, files=files).status_code == 422
    assert client.post('/api/talleres', headers=signin(client, 2), data=fields, files=files).status_code == 403

def test_receptionist_can_register_and_cannot_manage_roles(client, monkeypatch, tmp_path):
    from app.models import User
    from app.config import settings
    from app.security import passwords
    monkeypatch.setattr(settings, 'upload_dir', tmp_path)
    with database.SessionLocal.begin() as db:
        role = db.scalar(select(Role).where(Role.workshop_id == 1, Role.system_code == 'receptionist'))
        db.add(User(id=4, workshop_id=1, name='Recepcionista', email='u4@example.com', role=role.id, password_hash=passwords.hash('Clave123')))
        db.add(State(id='13', name='Hidalgo')); db.flush()
        db.add(Municipality(id=1, state_id='13', code='076', name='Tula de Allende'))
        db.add(PostalCode(code='42800')); db.flush()
        db.add(Colony(id=1, postal_code='42800', municipality_id=1, source_id='1', name='Centro'))
    headers = signin(client, 4)
    assert client.post('/api/roles', headers=headers, json={'name':'Supervisor'}).status_code == 403
    image = BytesIO(); Image.new('RGB', (8,8)).save(image, format='JPEG')
    fields = dict(name='Taller Recepción', rfc='trl010101ab1', email='recepcion@example.com', street_number='Calle 2', postal_code='42800', state_id='13', municipality_id='1', colony_id='1')
    assert client.post('/api/talleres', headers=headers, data=fields, files={'photo': ('foto.jpg', image.getvalue(), 'image/jpeg')}).status_code == 201


def test_inactive_role_revokes_login(client):
    headers = signin(client)
    assert client.delete('/api/roles/client', headers=headers).status_code == 200
    response = client.post('/api/auth/login', json={'workshop':'uno','email':'u2@example.com','password':'Clave123'})
    assert response.status_code == 401
