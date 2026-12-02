"""Esquema inicial M01. Revisado y explícito; no depende de modelos futuros."""
from alembic import op
import sqlalchemy as sa

revision = '0001_m01'
down_revision = None
branch_labels = None
depends_on = None
MYSQL = {'mysql_engine': 'InnoDB', 'mysql_charset': 'utf8mb4', 'mysql_collate': 'utf8mb4_unicode_ci'}

def upgrade():
    op.create_table('roles',
        sa.Column('id', sa.String(32), nullable=False),
        sa.Column('name', sa.String(80), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_roles'),
        sa.UniqueConstraint('name', name='uq_roles_name'), **MYSQL)
    op.create_table('workshops',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('slug', sa.String(64), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_workshops'),
        sa.UniqueConstraint('slug', name='uq_workshops_slug'), **MYSQL)
    op.create_table('users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('workshop_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('email', sa.String(254), nullable=False),
        sa.Column('role', sa.String(32), nullable=False),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False),
        sa.Column('failures', sa.Integer(), nullable=False),
        sa.Column('locked_until', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['workshop_id'], ['workshops.id'], name='fk_users_workshop_id_workshops'),
        sa.ForeignKeyConstraint(['role'], ['roles.id'], name='fk_users_role_roles'),
        sa.PrimaryKeyConstraint('id', name='pk_users'),
        sa.UniqueConstraint('workshop_id', 'email', name='uq_users_workshop_email'), **MYSQL)
    op.create_index('ix_users_workshop_id', 'users', ['workshop_id'])
    op.create_table('sessions',
        sa.Column('id', sa.String(64), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('refresh_hash', sa.String(64), nullable=False),
        sa.Column('csrf_hash', sa.String(64), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('revoked', sa.Boolean(), nullable=False),
        sa.Column('agent', sa.String(255), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_sessions_user_id_users'),
        sa.PrimaryKeyConstraint('id', name='pk_sessions'),
        sa.UniqueConstraint('refresh_hash', name='uq_sessions_refresh_hash'), **MYSQL)
    op.create_index('ix_sessions_user_id', 'sessions', ['user_id'])
    op.create_table('password_resets',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('token_hash', sa.String(64), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('used', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_password_resets_user_id_users'),
        sa.PrimaryKeyConstraint('id', name='pk_password_resets'),
        sa.UniqueConstraint('token_hash', name='uq_password_resets_token_hash'), **MYSQL)
    op.create_index('ix_password_resets_user_id', 'password_resets', ['user_id'])
    op.create_table('role_permissions',
        sa.Column('workshop_id', sa.Integer(), nullable=False),
        sa.Column('role', sa.String(32), nullable=False),
        sa.Column('permission', sa.String(64), nullable=False),
        sa.ForeignKeyConstraint(['workshop_id'], ['workshops.id'], name='fk_role_permissions_workshop_id_workshops'),
        sa.ForeignKeyConstraint(['role'], ['roles.id'], name='fk_role_permissions_role_roles'),
        sa.PrimaryKeyConstraint('workshop_id', 'role', 'permission', name='pk_role_permissions'), **MYSQL)
    op.create_table('audit_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('workshop_id', sa.Integer(), nullable=True),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(64), nullable=False),
        sa.Column('target', sa.String(120), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['workshop_id'], ['workshops.id'], name='fk_audit_events_workshop_id_workshops'),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], name='fk_audit_events_actor_id_users'),
        sa.PrimaryKeyConstraint('id', name='pk_audit_events'), **MYSQL)
    op.create_table('rate_buckets',
        sa.Column('key', sa.String(64), nullable=False),
        sa.Column('hits', sa.Integer(), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('key', name='pk_rate_buckets'), **MYSQL)

def downgrade():
    for table in ['rate_buckets', 'audit_events', 'role_permissions', 'password_resets', 'sessions', 'users', 'workshops', 'roles']:
        op.drop_table(table)
