"""Conservar reenvíos y reservar altas de taller pendientes de confirmación."""
from alembic import op
import sqlalchemy as sa

revision = '0013_pending_email_checks'
down_revision = '0012_client_duplicate_keys'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'client_email_resends',
        sa.Column('token_hash', sa.String(64), primary_key=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('client_email_verifications.user_id', ondelete='CASCADE'),
                  nullable=False),
        sa.Column('expires_at', sa.DateTime, nullable=False),
    )
    op.create_index('ix_client_email_resends_user_id', 'client_email_resends', ['user_id'])
    op.create_table(
        'pending_workshop_registrations',
        sa.Column('token_hash', sa.String(64), primary_key=True),
        sa.Column('expires_at', sa.DateTime, nullable=False),
        sa.Column('rfc', sa.String(13), nullable=False, unique=True),
        sa.Column('normalized_name', sa.String(240).with_variant(sa.String(240, collation='utf8mb4_bin'), 'mysql'),
                  nullable=False, unique=True),
        sa.Column('contact_email', sa.String(254), nullable=False, unique=True),
        sa.Column('account_email', sa.String(254), nullable=False, unique=True),
        sa.Column('account_name', sa.String(120), nullable=False),
        sa.Column('workshop_data', sa.JSON, nullable=False),
        sa.Column('filename', sa.String(255)),
    )
    op.create_index('ix_pending_workshop_registrations_expires_at', 'pending_workshop_registrations', ['expires_at'])


def downgrade():
    op.drop_table('pending_workshop_registrations')
    op.drop_table('client_email_resends')
