"""Estado de desactivación suave para talleres."""
from alembic import op
import sqlalchemy as sa

revision = '0007_workshop_status'
down_revision = '0006_vehicle_required_fields'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('workshops') as batch:
        batch.add_column(sa.Column('status', sa.String(8), nullable=False, server_default='activo'))
        batch.create_check_constraint('ck_workshops_status', "status IN ('activo','inactivo')")
    with op.batch_alter_table('workshops') as batch:
        batch.alter_column('status', existing_type=sa.String(8), server_default=None)


def downgrade():
    with op.batch_alter_table('workshops') as batch:
        batch.drop_constraint('ck_workshops_status', type_='check')
        batch.drop_column('status')
