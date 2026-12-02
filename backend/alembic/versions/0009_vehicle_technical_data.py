"""Agregar identificación interna y datos técnicos obligatorios del vehículo."""
from alembic import op
import sqlalchemy as sa
from uuid import uuid4


revision = '0009_vehicle_technical_data'
down_revision = '0008_client_required_contact'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('vehicles') as batch:
        batch.add_column(sa.Column('system_vin', sa.String(19), nullable=True))
        batch.add_column(sa.Column('version', sa.String(80), nullable=True))
        batch.add_column(sa.Column('color', sa.String(50), nullable=True))
        batch.add_column(sa.Column('mileage', sa.Integer(), nullable=True))
    bind = op.get_bind()
    for vehicle_id in bind.execute(sa.text('SELECT id FROM vehicles WHERE system_vin IS NULL')).scalars():
        bind.execute(sa.text('UPDATE vehicles SET system_vin = :value WHERE id = :id'),
                     {'id': vehicle_id, 'value': f'TM-{uuid4().hex[:16].upper()}'})
    # Los valores conservan la fila heredada y permiten identificar datos a completar.
    bind.execute(sa.text("UPDATE vehicles SET version = 'Sin versión' WHERE version IS NULL OR TRIM(version) = ''"))
    bind.execute(sa.text("UPDATE vehicles SET color = 'Sin color' WHERE color IS NULL OR TRIM(color) = ''"))
    bind.execute(sa.text('UPDATE vehicles SET mileage = 0 WHERE mileage IS NULL'))
    with op.batch_alter_table('vehicles') as batch:
        batch.alter_column('system_vin', existing_type=sa.String(19), nullable=False)
        batch.alter_column('version', existing_type=sa.String(80), nullable=False)
        batch.alter_column('color', existing_type=sa.String(50), nullable=False)
        batch.alter_column('mileage', existing_type=sa.Integer(), nullable=False)
        batch.create_unique_constraint('uq_vehicles_system_vin', ['system_vin'])
        batch.create_index('ix_vehicles_system_vin', ['system_vin'], unique=False)


def downgrade():
    with op.batch_alter_table('vehicles') as batch:
        batch.drop_index('ix_vehicles_system_vin')
        batch.drop_constraint('uq_vehicles_system_vin', type_='unique')
        batch.drop_column('mileage')
        batch.drop_column('color')
        batch.drop_column('version')
        batch.drop_column('system_vin')
