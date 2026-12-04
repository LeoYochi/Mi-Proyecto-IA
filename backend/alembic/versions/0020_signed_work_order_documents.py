"""Archive one physically signed PDF per issued original."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import LONGBLOB

revision = '0020_signed_work_order_documents'
down_revision = '0019_work_order_documents'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'work_order_signed_documents',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('original_document_id', sa.Integer, sa.ForeignKey('work_order_documents.id'), nullable=False, unique=True),
        sa.Column('original_version', sa.Integer, nullable=False),
        sa.Column('original_filename', sa.String(255), nullable=False),
        sa.Column('media_type', sa.String(32), nullable=False),
        sa.Column('size_bytes', sa.Integer, nullable=False),
        sa.Column('sha256', sa.String(64), nullable=False),
        sa.Column('uploaded_by_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('uploaded_by_name', sa.String(120), nullable=False),
        sa.Column('uploaded_at', sa.DateTime, nullable=False),
        sa.Column('pdf', sa.LargeBinary().with_variant(LONGBLOB(), 'mysql'), nullable=False),
    )
    op.create_index('ix_work_order_signed_documents_uploaded_by_id', 'work_order_signed_documents', ['uploaded_by_id'])


def downgrade():
    op.drop_table('work_order_signed_documents')
