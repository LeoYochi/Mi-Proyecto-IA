"""Foto opcional del vehículo."""
from alembic import op
import sqlalchemy as sa
revision='0005_vehicle_photo'
down_revision='0004_cv_history'
branch_labels=None
depends_on=None

def upgrade():
    op.add_column('vehicles',sa.Column('foto_url',sa.String(255),nullable=True))

def downgrade():
    op.drop_column('vehicles','foto_url')
