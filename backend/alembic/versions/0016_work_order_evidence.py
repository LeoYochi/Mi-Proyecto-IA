"""Add private photo metadata for work orders."""

import sqlalchemy as sa
from alembic import op

revision = '0016_work_order_evidence'
down_revision = '0015_work_orders'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'work_order_evidence',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('order_id', sa.Integer, sa.ForeignKey('work_orders.id'), nullable=False),
        sa.Column('filename', sa.String(36), unique=True, nullable=False),
        sa.Column('media_type', sa.String(10), nullable=False),
        sa.Column('size_bytes', sa.Integer, nullable=False),
        sa.Column('uploaded_by_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('uploaded_at', sa.DateTime, nullable=False),
        sa.CheckConstraint("media_type IN ('image/jpeg','image/png')", name='ck_order_evidence_media'),
        sa.CheckConstraint('size_bytes > 0', name='ck_order_evidence_size'),
    )
    op.create_index('ix_work_order_evidence_order_id', 'work_order_evidence', ['order_id'])
    op.create_index('ix_work_order_evidence_uploaded_by_id', 'work_order_evidence', ['uploaded_by_id'])


def downgrade():
    op.drop_table('work_order_evidence')
