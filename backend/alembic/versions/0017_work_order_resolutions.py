"""Store diagnosis or cancellation metadata without rewriting orders."""

import sqlalchemy as sa
from alembic import op

revision = '0017_work_order_resolutions'
down_revision = '0016_work_order_evidence'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'work_order_resolutions',
        sa.Column('order_id', sa.Integer, sa.ForeignKey('work_orders.id'), primary_key=True, autoincrement=False),
        sa.Column('actor_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('status', sa.String(10), nullable=False),
        sa.Column('note', sa.String(4000), nullable=False),
        sa.Column('created_at', sa.DateTime, nullable=False),
        sa.CheckConstraint("status IN ('completada','cancelada')", name='ck_work_order_resolution_status'),
    )
    op.create_index('ix_work_order_resolutions_actor_id', 'work_order_resolutions', ['actor_id'])


def downgrade():
    op.drop_table('work_order_resolutions')
