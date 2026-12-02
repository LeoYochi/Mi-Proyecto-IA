"""M02: status de clientes e identificación global de vehículos."""
import re
from alembic import op
import sqlalchemy as sa

revision = '0003_m02'
down_revision = '0002_roles_workshops'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    rows = bind.execute(sa.text('SELECT id, vin, plate FROM vehicles ORDER BY id')).mappings().all()
    values, vins, plates = [], set(), set()
    # Verificar todo antes de modificar DDL: no inventar identificadores ni borrar registros.
    for row in rows:
        vin = (row['vin'] or '').strip().upper()
        plate = re.sub(r'[\s-]+', '', (row['plate'] or '').upper())
        if not re.fullmatch(r'[A-HJ-NPR-Z0-9]{17}', vin) or not re.fullmatch(r'[A-Z0-9]{3,20}', plate):
            raise RuntimeError(f"Vehículo {row['id']}: corregir VIN/placa antes de migrar M02")
        if vin in vins or plate in plates:
            raise RuntimeError('Resolver VIN o placas duplicados entre talleres antes de migrar M02')
        vins.add(vin); plates.add(plate)
        values.append(dict(id=row['id'], vin=vin, plate=plate))
    for value in values:
        bind.execute(sa.text('UPDATE vehicles SET vin=:vin, plate=:plate WHERE id=:id'), value)
    with op.batch_alter_table('clients') as batch:
        batch.drop_constraint('ck_clients_status', type_='check')
        batch.create_check_constraint('ck_clients_status', "status IN ('activo','suspendido','inactivo')")
    with op.batch_alter_table('vehicles') as batch:
        batch.drop_constraint('uq_vehicles_tenant_vin', type_='unique')
        batch.alter_column('vin', existing_type=sa.String(17), nullable=False)
        batch.alter_column('plate', existing_type=sa.String(20), nullable=False)
        batch.alter_column('brand', existing_type=sa.String(80), nullable=True)
        batch.alter_column('model', existing_type=sa.String(80), nullable=True)
        batch.create_unique_constraint('uq_vehicles_vin', ['vin'])
        batch.create_unique_constraint('uq_vehicles_plate', ['plate'])


def downgrade():
    bind = op.get_bind()
    if bind.scalar(sa.text("SELECT COUNT(*) FROM clients WHERE status='suspendido'")):
        raise RuntimeError('Resolver clientes suspendidos antes de regresar a M01')
    if bind.scalar(sa.text('SELECT COUNT(*) FROM vehicles WHERE brand IS NULL OR model IS NULL')):
        raise RuntimeError('Completar marca y modelo antes de regresar a M01')
    with op.batch_alter_table('vehicles') as batch:
        batch.drop_constraint('uq_vehicles_vin', type_='unique')
        batch.drop_constraint('uq_vehicles_plate', type_='unique')
        batch.alter_column('vin', existing_type=sa.String(17), nullable=True)
        batch.alter_column('plate', existing_type=sa.String(20), nullable=True)
        batch.alter_column('brand', existing_type=sa.String(80), nullable=False)
        batch.alter_column('model', existing_type=sa.String(80), nullable=False)
        batch.create_unique_constraint('uq_vehicles_tenant_vin', ['workshop_id', 'vin'])
    with op.batch_alter_table('clients') as batch:
        batch.drop_constraint('ck_clients_status', type_='check')
        batch.create_check_constraint('ck_clients_status', "status IN ('activo','inactivo')")
