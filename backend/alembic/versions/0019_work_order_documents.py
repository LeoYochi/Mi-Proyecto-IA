"""Store the immutable original PDF and signer names for each work order."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import MEDIUMBLOB

revision = '0019_work_order_documents'
down_revision = '0018_work_order_pricing'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'work_order_documents',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('order_id', sa.Integer, sa.ForeignKey('work_orders.id'), nullable=False, unique=True),
        sa.Column('issued_by_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('administrator_name', sa.String(120), nullable=False),
        sa.Column('client_name', sa.String(120), nullable=False),
        sa.Column('issued_at', sa.DateTime, nullable=False),
        sa.Column('version', sa.Integer, nullable=False),
        sa.Column('sha256', sa.String(64), nullable=False),
        sa.Column('pdf', sa.LargeBinary().with_variant(MEDIUMBLOB(), 'mysql'), nullable=False),
    )
    op.create_index('ix_work_order_documents_issued_by_id', 'work_order_documents', ['issued_by_id'])


def downgrade():
    op.drop_table('work_order_documents')
