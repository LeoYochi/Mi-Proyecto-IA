"""Add work orders and one durable folio counter per workshop."""

import sqlalchemy as sa
from alembic import op

revision = '0015_work_orders'
down_revision = '0014_user_authenticators'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('workshops', sa.Column('last_order_folio', sa.Integer, server_default=sa.text('0'), nullable=False))
    op.create_table(
        'work_orders',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('workshop_id', sa.Integer, sa.ForeignKey('workshops.id'), nullable=False),
        sa.Column('folio', sa.Integer, nullable=False),
        sa.Column('client_id', sa.Integer, nullable=False),
        sa.Column('vehicle_id', sa.Integer, nullable=False),
        sa.Column('received_by_id', sa.Integer, nullable=False),
        sa.Column('mechanic_id', sa.Integer, nullable=True),
        sa.Column('intake_at', sa.DateTime, nullable=False),
        sa.Column('intake_mileage', sa.Integer, nullable=False),
        sa.Column('reason', sa.String(1000), nullable=False),
        sa.Column('observations', sa.String(2000), nullable=False),
        sa.Column('status', sa.String(10), nullable=False, server_default='activa'),
        sa.Column('created_at', sa.DateTime, nullable=False),
        sa.Column('updated_at', sa.DateTime, nullable=False),
        sa.UniqueConstraint('workshop_id', 'folio', name='uq_work_orders_workshop_folio'),
        sa.ForeignKeyConstraint(['workshop_id', 'client_id'], ['clients.workshop_id', 'clients.id'], name='fk_work_orders_client'),
        sa.ForeignKeyConstraint(['workshop_id', 'vehicle_id'], ['vehicles.workshop_id', 'vehicles.id'], name='fk_work_orders_vehicle'),
        sa.ForeignKeyConstraint(['workshop_id', 'received_by_id'], ['users.workshop_id', 'users.id'], name='fk_work_orders_receiver'),
        sa.ForeignKeyConstraint(['workshop_id', 'mechanic_id'], ['users.workshop_id', 'users.id'], name='fk_work_orders_mechanic'),
        sa.CheckConstraint("status IN ('activa','completada','cancelada')", name='ck_work_orders_status'),
        sa.CheckConstraint('intake_mileage >= 0', name='ck_work_orders_mileage'),
    )
    for name, column in (('client', 'client_id'), ('vehicle', 'vehicle_id'),
                         ('receiver', 'received_by_id'), ('mechanic', 'mechanic_id')):
        op.create_index(f'ix_work_orders_workshop_{name}', 'work_orders', ['workshop_id', column])


def downgrade():
    op.drop_table('work_orders')
    op.drop_column('workshops', 'last_order_folio')
