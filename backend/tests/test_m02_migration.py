import pytest
from sqlalchemy import create_engine, text
from alembic import command
from alembic.config import Config


def legacy_database(connection, config, duplicate=False):
    config.attributes['connection']=connection
    command.upgrade(config,'0002_roles_workshops')
    for wid in [1,2]:
        connection.execute(text("INSERT INTO workshops (id,name,slug,created_at) VALUES (:id,:name,:slug,CURRENT_TIMESTAMP)"),dict(id=wid,name=f'Taller {wid}',slug=f'taller-{wid}'))
        connection.execute(text("INSERT INTO clients (id,workshop_id,name,status,created_at) VALUES (:id,:id,'Cliente','activo',CURRENT_TIMESTAMP)"),dict(id=wid))
    connection.execute(text("INSERT INTO vehicles (workshop_id,client_id,vin,plate,brand,model,year,status,created_at) VALUES (1,1,'1hgcm82633a004352','abc- 123','Marca','Modelo',2000,'activo',CURRENT_TIMESTAMP)"))
    if duplicate:
        connection.execute(text("INSERT INTO vehicles (workshop_id,client_id,vin,plate,brand,model,year,status,created_at) VALUES (2,2,'1HGCM82633A004352','DEF123','Marca','Modelo',2000,'activo',CURRENT_TIMESTAMP)"))


def test_migration_normalizes_legacy_vehicle():
    engine=create_engine('sqlite://')
    with engine.begin() as connection:
        config=Config('alembic.ini');legacy_database(connection,config)
        command.upgrade(config,'head')
        row=connection.execute(text('SELECT vin,plate,system_vin,version,color,mileage FROM vehicles')).one()
        assert tuple(row[:2])==('1HGCM82633A004352','ABC123')
        assert row.system_vin.startswith('TM-') and len(row.system_vin) == 19
        assert tuple(row[3:]) == ('Sin versión', 'Sin color', 0)
        assert connection.execute(text('SELECT email,phone FROM clients WHERE id=1')).one() == (
            'cliente-1@pendiente.local', 'pendiente-1'
        )
        connection.execute(text("UPDATE clients SET status='suspendido' WHERE id=1"))
        assert connection.scalar(text("SELECT status FROM clients WHERE id=1"))=='suspendido'
    engine.dispose()


def test_migration_rejects_global_duplicates_without_changing_records():
    engine=create_engine('sqlite://')
    with engine.begin() as connection:
        config=Config('alembic.ini');legacy_database(connection,config,duplicate=True)
        with pytest.raises(RuntimeError,match='duplicados'):
            command.upgrade(config,'head')
        assert connection.scalar(text('SELECT version_num FROM alembic_version'))=='0002_roles_workshops'
        assert connection.scalar(text('SELECT plate FROM vehicles WHERE id=1'))=='abc- 123'
    engine.dispose()
