import pytest
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from app import database
from app.models import Client, ClientVehicle, Vehicle, Audit, User, Role
from app.security import passwords
from conftest import signin


def setup_vehicle(client):
    headers=signin(client)
    first=client.post('/api/clients',headers=headers,json={'name':'Juan Perez','email':'juan@example.com','phone':'5551234'}).json()
    second=client.post('/api/clients',headers=headers,json={'name':'Maria Lopez','email':'maria@example.com','phone':'5559876'}).json()
    vehicle=client.post(f"/api/clients/{first['id']}/vehicles",headers=headers,json={'vin':'1HGCM82633A004352','plate':'ABC-123','brand':'Honda','model':'Accord','version':'EX','year':2003,'color':'Plata','mileage':1000}).json()
    assert 'id' in vehicle
    return headers,first,second,vehicle


def role_user(client, code, uid=4):
    with database.SessionLocal.begin() as db:
        role=db.scalar(select(Role).where(Role.workshop_id==1,Role.system_code==code))
        db.add(User(id=uid,workshop_id=1,name=code,email=f'u{uid}@example.com',role=role.id,password_hash=passwords.hash('Clave123')))
    return signin(client,uid)


def test_own_vehicles_uses_current_owner_and_linked_account(client):
    admin, first, second, vehicle = setup_vehicle(client)
    owner = signin(client, 2)
    path = '/api/me/vehicles'
    assert client.get(path).status_code == 401
    assert client.get(path, headers=admin).status_code == 403
    assert client.get(path, headers=owner).json()['items'] == []
    with database.SessionLocal.begin() as db:
        db.get(Client, first['id']).user_id = 2
    result = client.get(path, headers=owner).json()
    assert result['total'] == 1
    assert [item['id'] for item in result['items']] == [vehicle['id']]
    assert client.put(f"/api/vehicles/{vehicle['id']}", headers=owner, json={}).status_code == 403
    assert client.post(f"/api/vehicles/{vehicle['id']}/owner", headers=admin,
                       json={'client_id': second['id']}).status_code == 200
    assert client.get(path, headers=owner).json()['items'] == []


def test_reception_cannot_deactivate_using_any_route(client):
    headers,first,second,vehicle=setup_vehicle(client)
    reception=role_user(client,'receptionist')
    cid=first['id']; vid=vehicle['id']
    assert client.post(f'/api/clients/{cid}/desactivar',headers=reception).status_code==403
    assert client.patch(f'/api/clients/{cid}/status',headers=reception,json={'status':'inactivo'}).status_code==403
    assert client.post(f'/api/vehicles/{vid}/desactivar',headers=reception).status_code==403
    assert client.post(f'/api/clients/{cid}/desactivar',headers=headers).status_code==200
    assert client.patch(f'/api/clients/{cid}/status',headers=reception,json={'status':'activo'}).status_code==403
    with database.SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Audit).where(Audit.action=='http.rejected.403'))==4


def test_duplicates_warn_require_acknowledgement_and_stay_scoped(client):
    headers,first,second,vehicle=setup_vehicle(client)
    candidate={'name':'  JUAN   PEREZ ', 'email':'juan@example.com', 'phone':'555-1234'}
    response=client.post('/api/clients/duplicates',headers=headers,json=candidate)
    assert response.status_code==200
    assert response.json()['matches'][0]['id']==first['id']
    assert set(response.json()['matches'][0]['reasons'])=={'nombre','teléfono','email'}
    assert client.post('/api/clients',headers=headers,json=candidate).status_code==409
    assert client.post('/api/clients',headers=headers,json={**candidate,'confirm_duplicates':True}).status_code==201
    other=signin(client,3,'dos')
    assert client.post('/api/clients/duplicates',headers=other,json=candidate).json()['matches']==[]


def test_change_owner_preserves_history_and_one_current_relation(client):
    headers,first,second,vehicle=setup_vehicle(client); vid=vehicle['id']
    response=client.post(f'/api/vehicles/{vid}/owner',headers=headers,json={'client_id':second['id']})
    assert response.status_code==200, response.text
    assert response.json()['ended_at'] is None
    assert client.get(f'/api/vehicles/{vid}/client',headers=headers).json()['client']['id']==second['id']
    assert client.get(f"/api/clients/{first['id']}/vehicles",headers=headers).json()['items']==[]
    assert len(client.get(f"/api/clients/{first['id']}/vehicles?history=true",headers=headers).json()['items'])==1
    history=client.get(f'/api/vehicles/{vid}/ownership-history',headers=headers).json()['items']
    assert len(history)==2 and history[0]['ended_at'] is None and history[1]['ended_at'] is not None
    assert history[1]['ended_at']==history[0]['started_at']
    assert client.post(f'/api/vehicles/{vid}/owner',headers=headers,json={'client_id':second['id']}).status_code==409
    with database.SessionLocal() as db:
        assert 'client_id' not in Vehicle.__table__.c
        assert db.scalar(select(func.count()).select_from(ClientVehicle).where(ClientVehicle.ended_at.is_(None)))==1
        db.add(ClientVehicle(workshop_id=1,vehicle_id=vid,client_id=first['id']))
        with pytest.raises(IntegrityError): db.flush()
        db.rollback()


def test_owner_change_scope_status_and_inactive_vehicle_operations(client):
    headers,first,second,vehicle=setup_vehicle(client);vid=vehicle['id']
    assert client.patch(f"/api/clients/{second['id']}/status",headers=headers,json={'status':'suspendido'}).status_code==200
    assert client.post(f'/api/vehicles/{vid}/owner',headers=headers,json={'client_id':second['id']}).status_code==403
    other=signin(client,3,'dos')
    own=client.post('/api/clients',headers=other,json={'name':'Otro propietario','email':'otro@example.com','phone':'5550000'}).json()
    assert client.post(f'/api/vehicles/{vid}/owner',headers=headers,json={'client_id':own['id']}).status_code==404
    assert client.get(f'/api/vehicles/{vid}/summary',headers=other).status_code==404
    assert client.post(f'/api/vehicles/{vid}/desactivar',headers=headers).status_code==200
    assert client.put(f'/api/vehicles/{vid}',headers=headers,json={'plate':'DEF123','brand':'Honda','model':'Accord','version':'EX','year':2003,'color':'Plata','mileage':1000}).status_code==403
    assert client.post(f'/api/vehicles/{vid}/owner',headers=headers,json={'client_id':first['id']}).status_code==403
    summary=client.get(f'/api/vehicles/{vid}/summary',headers=headers).json()
    assert summary['available_for_new_operations'] is False
    assert summary['current_client']['id']==first['id']
    assert len(client.get(f'/api/vehicles/{vid}/ownership-history',headers=headers).json()['items'])==1


def test_advisor_reads_summary_and_cannot_modify(client):
    headers,first,second,vehicle=setup_vehicle(client);vid=vehicle['id']
    advisor=role_user(client,'advisor')
    for path in [f'/api/vehicles/{vid}',f'/api/vehicles/{vid}/summary',f'/api/vehicles/{vid}/client',f"/api/clients/{first['id']}/vehicles",f'/api/vehicles/{vid}/ownership-history']:
        assert client.get(path,headers=advisor).status_code==200
    assert client.get('/api/vehicles?plate=abc-123',headers=advisor).json()['total']==1
    assert client.get('/api/vehicles?search=Honda',headers=advisor).json()['total']==1
    assert client.put(f'/api/vehicles/{vid}',headers=advisor,json={'plate':'DEF123','brand':'Honda','model':'Accord','version':'EX','year':2003,'color':'Plata','mileage':1000}).status_code==403
    assert client.post(f'/api/vehicles/{vid}/owner',headers=advisor,json={'client_id':second['id']}).status_code==403
    reception=role_user(client,'receptionist',5)
    updated=client.put(f'/api/vehicles/{vid}',headers=reception,json={'plate':'DEF-456','brand':'Honda','model':'Accord','version':'EX','year':2003,'color':'Plata','mileage':1000})
    assert updated.status_code==200 and updated.json()['plate']=='DEF456'
    with database.SessionLocal() as db:
        actions=set(db.scalars(select(Audit.action)))
        assert {'vehicle.summary.read','vehicle.updated','vehicle.client.read','client.vehicles.read','vehicle.history.read'}<=actions

def test_history_migration_copies_legacy_owner_and_refuses_lossy_downgrade():
    from sqlalchemy import create_engine, text
    from alembic import command
    from alembic.config import Config
    from test_m02_migration import legacy_database
    engine=create_engine('sqlite://')
    with engine.begin() as connection:
        config=Config('alembic.ini');legacy_database(connection,config)
        command.upgrade(config,'head')
        row=connection.execute(text('SELECT vehicle_id,client_id,ended_at,created_by FROM client_vehicles')).one()
        assert tuple(row)==(1,1,None,None)
        assert 'client_id' not in [r[1] for r in connection.execute(text('PRAGMA table_info(vehicles)'))]
        connection.execute(text("UPDATE client_vehicles SET ended_at=started_at"))
        connection.execute(text("INSERT INTO client_vehicles (workshop_id,client_id,vehicle_id,started_at) VALUES (1,1,1,CURRENT_TIMESTAMP)"))
        with pytest.raises(RuntimeError,match='historial'):
            command.downgrade(config,'0003_m02')
        assert connection.scalar(text('SELECT COUNT(*) FROM client_vehicles'))==2
    engine.dispose()

