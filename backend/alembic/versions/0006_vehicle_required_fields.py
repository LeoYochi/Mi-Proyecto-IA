"""Exigir datos técnicos completos para vehículos."""
from alembic import op
import sqlalchemy as sa

revision = '0006_vehicle_required_fields'
down_revision = '0005_vehicle_photo'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    incomplete = bind.execute(sa.text("""
        SELECT id FROM vehicles
        WHERE brand IS NULL OR TRIM(brand) = ''
           OR model IS NULL OR TRIM(model) = ''
           OR year IS NULL
        ORDER BY id
    """)).scalars().all()
    if incomplete:
        ids = ', '.join(str(vehicle_id) for vehicle_id in incomplete[:10])
        suffix = '…' if len(incomplete) > 10 else ''
        raise RuntimeError(
            f'Completar marca, modelo y año de los vehículos: {ids}{suffix} antes de aplicar 0006'
        )
    with op.batch_alter_table('vehicles') as batch:
        batch.alter_column('brand', existing_type=sa.String(80), nullable=False)
        batch.alter_column('model', existing_type=sa.String(80), nullable=False)
        batch.alter_column('year', existing_type=sa.Integer(), nullable=False)


def downgrade():
    with op.batch_alter_table('vehicles') as batch:
        batch.alter_column('year', existing_type=sa.Integer(), nullable=True)
        batch.alter_column('model', existing_type=sa.String(80), nullable=True)
        batch.alter_column('brand', existing_type=sa.String(80), nullable=True)
