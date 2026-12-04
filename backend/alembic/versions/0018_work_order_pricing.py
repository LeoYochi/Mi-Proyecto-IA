"""Persist finalized MXN concepts, subtotal, IVA and total."""

import sqlalchemy as sa
from alembic import op

revision = '0018_work_order_pricing'
down_revision = '0017_work_order_resolutions'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'work_order_pricing',
        sa.Column('order_id', sa.Integer, sa.ForeignKey('work_order_resolutions.order_id'), primary_key=True, autoincrement=False),
        sa.Column('subtotal', sa.Numeric(14, 2), nullable=False),
        sa.Column('tax_rate', sa.Numeric(5, 4), nullable=False),
        sa.Column('tax', sa.Numeric(14, 2), nullable=False),
        sa.Column('total', sa.Numeric(14, 2), nullable=False),
    )
    op.create_table(
        'work_order_concepts',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('order_id', sa.Integer, sa.ForeignKey('work_order_pricing.order_id'), nullable=False),
        sa.Column('description', sa.String(500), nullable=False),
        sa.Column('cost', sa.Numeric(12, 2), nullable=False),
        sa.Column('created_at', sa.DateTime, nullable=False),
        sa.CheckConstraint('cost >= 0', name='ck_work_order_concept_cost'),
    )
    op.create_index('ix_work_order_concepts_order_id', 'work_order_concepts', ['order_id'])


def downgrade():
    op.drop_table('work_order_concepts')
    op.drop_table('work_order_pricing')
