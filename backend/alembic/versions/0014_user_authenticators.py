"""Store confirmed TOTP credentials separately from passwords."""

from alembic import op
import sqlalchemy as sa


revision = '0014_user_authenticators'
down_revision = '0013_pending_email_checks'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'user_authenticators',
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), primary_key=True, autoincrement=False),
        sa.Column('encrypted_secret', sa.LargeBinary, nullable=False),
        sa.Column('last_accepted_step', sa.Integer, nullable=False),
    )
    op.create_table(
        'authenticator_enrollments',
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), primary_key=True, autoincrement=False),
        sa.Column('token_hash', sa.String(64), unique=True, nullable=False),
        sa.Column('encrypted_secret', sa.LargeBinary, nullable=False),
        sa.Column('expires_at', sa.DateTime, nullable=False),
        sa.Column('revealed', sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.add_column('sessions', sa.Column('totp_verified', sa.Boolean, nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column('sessions', 'totp_verified')
    op.drop_table('authenticator_enrollments')
    op.drop_table('user_authenticators')
