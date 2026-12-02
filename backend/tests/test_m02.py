import pytest
from sqlalchemy import select
from app import database
from app.models import Client, Vehicle, User, Role, Audit
from app.security import passwords
from app.validation import normalize_vin, normalize_plate
from conftest import signin

VIN = '1HGCM82633A004352'


def customer(client, headers, name='Juan Perez'):
    r = client.post('/api/clients', headers=headers, json={'name':name, 'email':'juan@example.com', 'phone':'5551234567'})
    assert r.status_code == 201, r.text
    return r.json()


def vehicle_for(client, headers, customer_id, vin=VIN, plate='ABC123', brand='Honda', model='Civic', year=2020):
    response = client.post(f'/api/clients/{customer_id}/vehicles', headers=headers,
                           json={'vin':vin, 'plate':plate, 'brand':brand, 'model':model, 'version':'Base', 'year':year, 'color':'Azul', 'mileage':1000})
    assert response.status_code == 201, response.text
    return response.json()


def test_client_workshop_assignment_and_isolation(client):
    headers = signin(client)
    item = customer(client, headers)
    assert item['workshop_id'] == 1 and item['status'] == 'activo'
    assert client.post('/api/clients', headers=headers, json={'name':'Cliente', 'email':'cliente@example.com', 'phone':'5550000000', 'workshop_id':2}).status_code == 422
    other = signin(client, 3, 'dos')
    assert client.get('/api/clients', headers=other).json()['total'] == 0
    for method, payload in [('GET', None), ('PUT', {
        'name': 'Intruso', 'email': 'intruso@example.com', 'phone': '5550000000',
    }), ('POST', None)]:
        assert client.request(method, f"/api/clients/{item['id']}" + ("/desactivar" if method == "POST" else ""), headers=other, json=payload).status_code == 404
    assert client.post(f"/api/clients/{item['id']}/vehicles", headers=other, json={'vin':VIN,'plate':'ABC123','brand':'Honda','model':'Civic','version':'Base','year':2020,'color':'Azul','mileage':1000}).status_code == 404
    assert client.get('/api/clients', headers=signin(client, 2)).status_code == 403


def test_update_only_client_contact_and_soft_delete(client):
    headers = signin(client); item = customer(client, headers)
    cid = item['id']
    with database.SessionLocal.begin() as db: db.get(Client,cid).user_id = 2
    for forbidden in [{'status':'suspendido'}, {'workshop_id':2}, {'user_id':1}, {'vehicles':[]}]:
        assert client.put(f'/api/clients/{cid}', headers=headers, json={'name':'Juan Perez', 'email':'juan@example.com', 'phone':'5551234567', **forbidden}).status_code == 422
    r = client.put(f'/api/clients/{cid}', headers=headers, json={'name':'Juan Pérez', 'email':'NUEVO@example.com', 'phone':'5559876543'})
    assert r.status_code == 200
    assert r.json()['email'] == 'nuevo@example.com'
    assert r.json()['status'] == 'activo'
    assert client.post(f'/api/clients/{cid}/vehicles', headers=headers, json={'vin':VIN, 'plate':'ABC-123','brand':'Honda','model':'Civic','version':'Base','year':2020,'color':'Azul','mileage':1000}).status_code == 201
    assert client.post(f'/api/clients/{cid}/desactivar', headers=headers).json()['status'] == 'inactivo'
    detail = client.get(f'/api/clients/{cid}', headers=headers).json()
    assert detail['vehicles'][0]['plate'] == 'ABC123'
    assert client.get('/api/clients', headers=headers).json()['total'] == 1
    with database.SessionLocal() as db:
        assert db.get(Client,cid).user_id == 2
        assert db.get(User,2).name == 'Persona 2'
        assert db.scalar(select(Audit).where(Audit.action=='client.deactivated')) is not None


@pytest.mark.parametrize('status', ['suspendido','inactivo'])
def test_block_vehicle_association_for_nonactive_client(client, status):
    headers=signin(client); cid=customer(client,headers)['id']
    assert client.patch(f'/api/clients/{cid}/status',headers=headers,json={'status':status}).status_code==200
    for path, body in [(f'/api/clients/{cid}/vehicles', {'vin':VIN,'plate':'ABC123','brand':'Honda','model':'Civic','version':'Base','year':2020,'color':'Azul','mileage':1000}), ('/api/vehicles', {'client_id':cid,'vin':VIN,'plate':'ABC123','brand':'Honda','model':'Civic','version':'Base','year':2020,'color':'Azul','mileage':1000})]:
        response=client.post(path,headers=headers,json=body)
        assert response.status_code==403
        assert response.json()['detail']=='El cliente debe estar activo'
    with database.SessionLocal() as db:
        assert db.scalar(select(Vehicle.id)) is None
        assert db.scalar(select(Audit).where(Audit.action=='http.rejected.403',Audit.actor_id==1,Audit.workshop_id==1)) is not None
    assert client.patch(f'/api/clients/{cid}/status',headers=headers,json={'status':'activo'}).status_code==200
    assert client.post(f'/api/clients/{cid}/vehicles',headers=headers,json={'vin':VIN,'plate':'ABC123','brand':'Honda','model':'Civic','version':'Base','year':2020,'color':'Azul','mileage':1000}).status_code==201


def test_vehicle_normalization_and_global_uniqueness(client):
    headers=signin(client); cid=customer(client,headers)['id']
    response=client.post('/api/vehicles',headers=headers,json={'client_id':cid,'vin':VIN.lower(),'plate':' abc- 123 ','brand':'Honda','model':'Civic','version':'Base','year':2020,'color':'Azul','mileage':1000})
    assert response.status_code==201
    assert response.json()['vin']==VIN and response.json()['plate']=='ABC123'
    assert response.json()['system_vin'].startswith('TM-')
    assert len(response.json()['system_vin']) == 19
    other=signin(client,3,'dos'); other_id=customer(client,other,'Otro cliente')['id']
    for vin,plate in [(VIN,'ZZZ999'),('2HGCM82633A004352',' abc-123 ')]:
        response=client.post(f'/api/clients/{other_id}/vehicles',headers=other,json={'vin':vin,'plate':plate,'brand':'Honda','model':'Civic','version':'Base','year':2020,'color':'Azul','mileage':1000})
        assert response.status_code==409
        detail = response.json()['detail']
        assert detail['code'] == 'duplicate_vehicle'
        assert detail['fields'] == {}
        assert detail['message'] == 'No se pudo guardar el vehículo por un conflicto de unicidad'
    assert client.get(f'/api/clients/{other_id}',headers=other).json()['vehicles']==[]
    assert client.post(f'/api/clients/{cid}/vehicles',headers=headers,json={'vin':'I'+VIN[1:],'plate':'DEF123','brand':'Honda','model':'Civic','version':'Base','year':2020,'color':'Azul','mileage':1000}).status_code==422
    assert client.post(f'/api/clients/{cid}/vehicles',headers=headers,json={'vin':'2'+VIN[1:],'plate':'AB#123','brand':'Honda','model':'Civic','version':'Base','year':2020,'color':'Azul','mileage':1000}).status_code==422


def test_receptionist_allowed_and_advisor_denied(client):
    with database.SessionLocal.begin() as db:
        for uid,code in [(4,'receptionist'),(5,'advisor')]:
            role=db.scalar(select(Role).where(Role.workshop_id==1,Role.system_code==code))
            db.add(User(id=uid, workshop_id=1, name=code, email=f'u{uid}@example.com',role=role.id,password_hash=passwords.hash('Clave123')))
    headers=signin(client,4); cid=customer(client,headers)['id']
    assert client.post(f'/api/clients/{cid}/vehicles',headers=headers,json={'vin':VIN,'plate':'ABC123','brand':'Honda','model':'Civic','version':'Base','year':2020,'color':'Azul','mileage':1000}).status_code==201
    advisor=signin(client,5)
    assert client.post('/api/clients',headers=advisor,json={'name':'Cliente','email':'cliente@example.com','phone':'5550000000'}).status_code==403
    assert client.post(f'/api/clients/{cid}/vehicles',headers=advisor,json={'vin':'2'+VIN[1:],'plate':'DEF123','brand':'Honda','model':'Civic','version':'Base','year':2020,'color':'Azul','mileage':1000}).status_code==403


@pytest.mark.parametrize('body', [
    {'name':'Cliente sin correo', 'phone':'5551234567'},
    {'name':'Cliente sin teléfono', 'email':'cliente@example.com'},
    {'name':'Cliente con correo vacío', 'email':'   ', 'phone':'5551234567'},
    {'name':'Cliente con teléfono vacío', 'email':'cliente@example.com', 'phone':'   '},
])
def test_client_requires_email_and_phone(client, body):
    headers = signin(client)
    cid = customer(client, headers)['id']
    response = client.post('/api/clients', headers=headers, json=body)
    assert response.status_code == 422
    assert client.put(f'/api/clients/{cid}', headers=headers, json=body).status_code == 422


@pytest.mark.parametrize('value', ['1HGCM82633A00435', '1HGCM82633A0043523', '1IGCM82633A004352','1OGCM82633A004352','1QGCM82633A004352'])
def test_invalid_vin(value):
    with pytest.raises(ValueError): normalize_vin(value)


def test_plate_normalization():
    assert normalize_plate(' abc - 123\t')=='ABC123'
    with pytest.raises(ValueError): normalize_plate('A#12')


def test_update_vehicle_preserves_vin_normalizes_plate_and_audits(client):
    headers = signin(client)
    cid = customer(client, headers)['id']
    first = vehicle_for(client, headers, cid)
    second = vehicle_for(client, headers, cid, '2HGCM82633A004352', 'XYZ789')

    response = client.put(f"/api/vehicles/{first['id']}", headers=headers, json={
        'plate':' abc- 123 ', 'brand':' Honda ',
        'model':' Civic ', 'version':' Touring ', 'year':2020, 'color':' Azul ', 'mileage':1234,
    })
    assert response.status_code == 200, response.text
    assert {key:response.json()[key] for key in ['vin','plate','brand','model','version','year','color','mileage']} == {
        'vin':VIN, 'plate':'ABC123', 'brand':'Honda', 'model':'Civic', 'version':'Touring', 'year':2020, 'color':'Azul', 'mileage':1234,
    }

    duplicate_plate = client.put(f"/api/vehicles/{first['id']}", headers=headers, json={
        'plate':'xyz-789', 'brand':'Honda', 'model':'Civic', 'version':'Base', 'year':2020, 'color':'Azul', 'mileage':1000,
    })
    assert duplicate_plate.status_code == 409
    assert duplicate_plate.json()['detail']['field'] == 'plate'
    assert duplicate_plate.json()['detail']['message'] == 'La placa ya está registrada'

    vin_update = client.put(f"/api/vehicles/{first['id']}", headers=headers, json={
        'vin':second['vin'], 'plate':'NEW123', 'brand':'Honda', 'model':'Civic', 'version':'Base', 'year':2020, 'color':'Azul', 'mileage':1000,
    })
    assert vin_update.status_code == 422
    assert 'vin' in {error['loc'][-1] for error in vin_update.json()['detail']['errors']}

    with database.SessionLocal() as db:
        event = db.scalar(select(Audit).where(Audit.action == 'vehicle.updated', Audit.actor_id == 1))
        assert event is not None and event.target == f"vehicle:{first['id']}" and event.created_at is not None


def test_update_vehicle_reports_pydantic_errors_by_field(client):
    headers = signin(client)
    cid = customer(client, headers)['id']
    item = vehicle_for(client, headers, cid)
    response = client.put(f"/api/vehicles/{item['id']}", headers=headers, json={
        'plate':'ABC123', 'brand':'Honda', 'model':'Civic', 'version':'Base', 'year':2200, 'color':'Azul', 'mileage':1000,
    })
    assert response.status_code == 422
    detail = response.json()['detail']
    assert detail['message'] == 'Revisa los campos del vehículo'
    assert {error['loc'][-1] for error in detail['errors']} >= {'year'}

    missing = client.put(f"/api/vehicles/{item['id']}", headers=headers, json={
        'plate':'ABC123', 'brand':'   ', 'model':None, 'version':None, 'year':None, 'color':None, 'mileage':None,
    })
    assert missing.status_code == 422
    fields = {error['loc'][-1] for error in missing.json()['detail']['errors']}
    assert {'brand', 'model', 'version', 'year', 'color', 'mileage'} <= fields


def test_update_vehicle_is_workshop_scoped_and_only_admin_or_receptionist(client):
    admin_headers = signin(client)
    cid = customer(client, admin_headers)['id']
    item = vehicle_for(client, admin_headers, cid)
    other_workshop = signin(client, 3, 'dos')
    assert client.put(f"/api/vehicles/{item['id']}", headers=other_workshop,
                      json={'plate':'ABC123','brand':'Honda','model':'Civic','version':'Base','year':2020,'color':'Azul','mileage':1000}).status_code == 404

    with database.SessionLocal.begin() as db:
        role = db.scalar(select(Role).where(Role.workshop_id == 1, Role.system_code == 'receptionist'))
        db.add(User(id=4, workshop_id=1, name='Recepción', email='u4@example.com',
                    role=role.id, password_hash=passwords.hash('Clave123')))
        advisor_role = db.scalar(select(Role).where(Role.workshop_id == 1, Role.system_code == 'advisor'))
        db.add(User(id=5, workshop_id=1, name='Asesor', email='u5@example.com',
                    role=advisor_role.id, password_hash=passwords.hash('Clave123')))

    receptionist = signin(client, 4)
    response = client.put(f"/api/vehicles/{item['id']}", headers=receptionist,
                          json={'plate':'abc-123', 'brand':'Mazda','model':'3','version':'Touring','year':2020,'color':'Rojo','mileage':1000})
    assert response.status_code == 200, response.text
    assert response.json()['brand'] == 'Mazda'

    advisor = signin(client, 5)
    denied = client.put(f"/api/vehicles/{item['id']}", headers=advisor,
                        json={'plate':'ABC123'})
    assert denied.status_code == 403

