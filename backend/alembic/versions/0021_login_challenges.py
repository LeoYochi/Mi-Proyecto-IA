"""Add short-lived password-verified login challenges."""

import sqlalchemy as sa
from alembic import op

revision = '0021_login_challenges'
down_revision = '0020_signed_work_order_documents'
branch_labels = None
depends_on = None


def upgrade():
    op.create_index('ix_users_email_login', 'users', ['email'])
    op.create_table(
        'login_challenges',
        sa.Column('token_hash', sa.String(64), primary_key=True),
        sa.Column('accounts', sa.JSON, nullable=False),
        sa.Column('expires_at', sa.DateTime, nullable=False),
    )
    op.create_index('ix_login_challenges_expires_at', 'login_challenges', ['expires_at'])


def downgrade():
    op.drop_table('login_challenges')
    op.drop_index('ix_users_email_login', table_name='users')
