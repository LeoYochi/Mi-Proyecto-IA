"""Guardar verificaciones de correo vinculadas a una cuenta y su ficha."""
from alembic import op
import sqlalchemy as sa

revision = '0010_client_email_verification'
down_revision = '0009_vehicle_technical_data'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'client_email_verifications',
        sa.Column('user_id', sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column('workshop_id', sa.Integer(), nullable=False),
        sa.Column('client_id', sa.Integer(), nullable=False),
        sa.Column('email', sa.String(254), nullable=False),
        sa.Column('token_hash', sa.String(64), nullable=False, unique=True),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('used', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['workshop_id', 'client_id'], ['clients.workshop_id', 'clients.id'],
                                name='fk_email_verification_client'),
        sa.ForeignKeyConstraint(['workshop_id', 'user_id'], ['users.workshop_id', 'users.id'],
                                name='fk_email_verification_user'),
        mysql_engine='InnoDB', mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci',
    )


def downgrade():
    op.execute(sa.text(
        'UPDATE users SET active = FALSE WHERE id IN '
        '(SELECT user_id FROM client_email_verifications WHERE used = FALSE)'
    ))
    op.drop_table('client_email_verifications')
