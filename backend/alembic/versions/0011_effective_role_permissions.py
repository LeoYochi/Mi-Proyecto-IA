"""Conceder los permisos que corresponden al acceso previo de cada rol."""
from alembic import op
import sqlalchemy as sa

revision = '0011_effective_role_permissions'
down_revision = '0010_client_email_verification'
branch_labels = None
depends_on = None

ADMIN = ('users.read', 'users.write', 'roles.manage', 'clients.deactivate', 'vehicles.deactivate')
STAFF = ('clients.read', 'clients.write', 'vehicles.write', 'workshops.read',
         'workshops.write', 'workshops.reactivate')
BASELINE = {
    'admin': ADMIN + STAFF + ('vehicles.read',),
    'receptionist': STAFF + ('vehicles.read',),
    'advisor': ('vehicles.read',),
    'technician': ('vehicles.read',),
    'client': ('vehicles.own',),
}
NEW_CODES = ('clients.deactivate', 'vehicles.deactivate', 'vehicles.own',
             'workshops.read', 'workshops.write', 'workshops.reactivate')


def upgrade():
    op.add_column('role_permissions', sa.Column('s03_backfilled', sa.Boolean(),
                                                nullable=False, server_default=sa.false()))
    bind = op.get_bind()
    grants = sa.table(
        'role_permissions', sa.column('workshop_id', sa.Integer()), sa.column('role', sa.String()),
        sa.column('permission', sa.String()), sa.column('s03_backfilled', sa.Boolean()),
    )
    roles = sa.table('roles', sa.column('id'), sa.column('workshop_id'), sa.column('system_code'))
    for code, permissions in BASELINE.items():
        for permission in permissions:
            missing = ~sa.exists(sa.select(1).select_from(grants).where(
                grants.c.workshop_id == roles.c.workshop_id,
                grants.c.role == roles.c.id, grants.c.permission == permission,
            ))
            bind.execute(grants.insert().from_select(
                ['workshop_id', 'role', 'permission', 's03_backfilled'],
                sa.select(roles.c.workshop_id, roles.c.id, sa.literal(permission), sa.true())
                  .where(roles.c.system_code == code, missing),
            ))


def downgrade():
    grants = sa.table('role_permissions', sa.column('permission'), sa.column('s03_backfilled', sa.Boolean()))
    op.get_bind().execute(grants.delete().where(
        sa.or_(grants.c.s03_backfilled.is_(True), grants.c.permission.in_(NEW_CODES))
    ))
    op.drop_column('role_permissions', 's03_backfilled')
