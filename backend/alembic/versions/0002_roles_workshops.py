"""Roles por taller, registro de talleres, domicilios, clientes y vehículos."""
from datetime import datetime, timezone
import unicodedata
import uuid
from alembic import op
import sqlalchemy as sa

revision = '0002_roles_workshops'
down_revision = '0001_m01'
branch_labels = None
depends_on = None
MYSQL = dict(mysql_engine='InnoDB', mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci')
NORMALIZED = sa.String(160).with_variant(sa.String(160, collation='utf8mb4_bin'), 'mysql')
def normalized(value): return ' '.join(unicodedata.normalize('NFKC', value).split()).casefold()

def upgrade():
    bind = op.get_bind()
    old_roles = bind.execute(sa.text('SELECT id, name FROM roles ORDER BY id')).mappings().all()
    workshops = bind.execute(sa.text('SELECT id, name FROM workshops ORDER BY id')).mappings().all()
    if old_roles and not workshops: raise RuntimeError('Existen roles sin taller; asignar un taller antes de migrar')
    names = [normalized(w['name']) for w in workshops]
    if len(names) != len(set(names)): raise RuntimeError('Resolver nombres de talleres duplicados antes de migrar')
    with op.batch_alter_table('roles') as batch:
        batch.drop_constraint('uq_roles_name', type_='unique')
        batch.add_column(sa.Column('workshop_id', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('system_code', sa.String(32), nullable=True))
        batch.add_column(sa.Column('normalized_name', NORMALIZED, nullable=True))
        batch.add_column(sa.Column('description', sa.String(500), nullable=True))
        batch.add_column(sa.Column('status', sa.String(8), nullable=False, server_default='activo'))
        batch.create_foreign_key('fk_roles_workshop_id_workshops', 'workshops', ['workshop_id'], ['id'])
    if workshops:
        first = workshops[0]['id']
        for role in old_roles:
            bind.execute(sa.text('UPDATE roles SET workshop_id=:wid, system_code=:code, normalized_name=:name WHERE id=:id'),
                         dict(wid=first, code=role['id'], name=normalized(role['name']), id=role['id']))
        for workshop in workshops[1:]:
            for role in old_roles:
                new_id = uuid.uuid4().hex
                bind.execute(sa.text('INSERT INTO roles (id,name,workshop_id,system_code,normalized_name,status) VALUES (:id,:name,:wid,:code,:normalized,:status)'),
                             dict(id=new_id, name=role['name'], wid=workshop['id'], code=role['id'], normalized=normalized(role['name']), status='activo'))
                bind.execute(sa.text('UPDATE users SET role=:new WHERE workshop_id=:wid AND role=:old'), dict(new=new_id, wid=workshop['id'], old=role['id']))
                bind.execute(sa.text('UPDATE role_permissions SET role=:new WHERE workshop_id=:wid AND role=:old'), dict(new=new_id, wid=workshop['id'], old=role['id']))
    with op.batch_alter_table('roles') as batch:
        batch.alter_column('workshop_id', existing_type=sa.Integer(), nullable=False)
        batch.alter_column('normalized_name', existing_type=NORMALIZED, nullable=False)
        batch.alter_column('status', existing_type=sa.String(8), server_default=None)
        batch.create_unique_constraint('uq_roles_workshop_name', ['workshop_id', 'normalized_name'])
        batch.create_unique_constraint('uq_roles_workshop_code', ['workshop_id', 'system_code'])
        batch.create_check_constraint('ck_roles_status', "status IN ('activo','inactivo')")
        batch.create_index('ix_roles_workshop_id', ['workshop_id'])
    op.create_table('states', sa.Column('id', sa.String(2), primary_key=True), sa.Column('name', sa.String(80), nullable=False), **MYSQL)
    op.create_table('municipalities', sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('state_id', sa.String(2), sa.ForeignKey('states.id'), nullable=False),
        sa.Column('code', sa.String(3), nullable=False), sa.Column('name', sa.String(120), nullable=False),
        sa.UniqueConstraint('state_id','code', name='uq_municipality_state_code'), **MYSQL)
    op.create_index('ix_municipalities_state_id', 'municipalities', ['state_id'])
    op.create_table('postal_codes', sa.Column('code', sa.String(5), primary_key=True), **MYSQL)
    op.create_table('colonies', sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('postal_code', sa.String(5), sa.ForeignKey('postal_codes.code'), nullable=False),
        sa.Column('municipality_id', sa.Integer(), sa.ForeignKey('municipalities.id'), nullable=False),
        sa.Column('source_id', sa.String(10), nullable=False), sa.Column('name', sa.String(160), nullable=False),
        sa.UniqueConstraint('postal_code','municipality_id','source_id', name='uq_colony_source'), **MYSQL)
    op.create_index('ix_colonies_postal_code', 'colonies', ['postal_code'])
    op.create_index('ix_colonies_municipality_id', 'colonies', ['municipality_id'])
    workshop_normal = sa.String(240).with_variant(sa.String(240, collation='utf8mb4_bin'), 'mysql')
    with op.batch_alter_table('workshops') as batch:
        batch.add_column(sa.Column('normalized_name', workshop_normal, nullable=True))
        batch.add_column(sa.Column('rfc', sa.String(13), nullable=True))
        batch.add_column(sa.Column('email', sa.String(254), nullable=True))
        batch.add_column(sa.Column('street_number', sa.String(180), nullable=True))
        batch.add_column(sa.Column('colony_id', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('photo_filename', sa.String(40), nullable=True))
        batch.add_column(sa.Column('created_by', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('registered_by_workshop_id', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')))
        batch.create_foreign_key('fk_workshops_colony_id_colonies', 'colonies', ['colony_id'], ['id'])
        batch.create_foreign_key('fk_workshops_created_by_users', 'users', ['created_by'], ['id'])
        batch.create_foreign_key('fk_workshops_registered_by_workshop_id_workshops', 'workshops', ['registered_by_workshop_id'], ['id'])
        for column in ['normalized_name','rfc','email','photo_filename']:
            batch.create_unique_constraint('uq_workshops_'+column, [column])
    for workshop in workshops:
        bind.execute(sa.text('UPDATE workshops SET normalized_name=:name WHERE id=:id'), dict(name=normalized(workshop['name']), id=workshop['id']))
    with op.batch_alter_table('workshops') as batch:
        batch.alter_column('created_at', existing_type=sa.DateTime(), server_default=None)
    with op.batch_alter_table('users') as batch:
        batch.create_unique_constraint('uq_users_workshop_id', ['workshop_id','id'])
    op.create_table('clients', sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('workshop_id', sa.Integer(), sa.ForeignKey('workshops.id'), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True), sa.Column('name', sa.String(120), nullable=False),
        sa.Column('email', sa.String(254), nullable=True), sa.Column('phone', sa.String(20), nullable=True),
        sa.Column('status', sa.String(8), nullable=False), sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('workshop_id','id', name='uq_clients_workshop_id'),
        sa.UniqueConstraint('workshop_id','user_id', name='uq_clients_user'),
        sa.ForeignKeyConstraint(['workshop_id','user_id'], ['users.workshop_id','users.id'], name='fk_clients_tenant_user'),
        sa.CheckConstraint("status IN ('activo','inactivo')", name='ck_clients_status'), **MYSQL)
    op.create_index('ix_clients_workshop_id', 'clients', ['workshop_id'])
    op.create_table('vehicles', sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('workshop_id', sa.Integer(), sa.ForeignKey('workshops.id'), nullable=False),
        sa.Column('client_id', sa.Integer(), nullable=False), sa.Column('plate', sa.String(20), nullable=True),
        sa.Column('vin', sa.String(17), nullable=True), sa.Column('brand', sa.String(80), nullable=False),
        sa.Column('model', sa.String(80), nullable=False), sa.Column('year', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(8), nullable=False), sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['workshop_id','client_id'], ['clients.workshop_id','clients.id'], name='fk_vehicles_tenant_client'),
        sa.UniqueConstraint('workshop_id','vin', name='uq_vehicles_tenant_vin'),
        sa.CheckConstraint("status IN ('activo','inactivo')", name='ck_vehicles_status'), **MYSQL)
    op.create_index('ix_vehicles_workshop_id', 'vehicles', ['workshop_id'])

def downgrade():
    bind = op.get_bind()
    if bind.scalar(sa.text('SELECT COUNT(*) FROM roles WHERE system_code IS NULL')):
        raise RuntimeError('No se puede volver al catálogo global conservando roles personalizados')
    for table in ['vehicles','clients']: op.drop_table(table)
    with op.batch_alter_table('users') as batch: batch.drop_constraint('uq_users_workshop_id', type_='unique')
    with op.batch_alter_table('workshops') as batch:
        for constraint in ['fk_workshops_colony_id_colonies','fk_workshops_created_by_users','fk_workshops_registered_by_workshop_id_workshops']:
            batch.drop_constraint(constraint, type_='foreignkey')
        for column in ['normalized_name','rfc','email','photo_filename']: batch.drop_constraint('uq_workshops_'+column, type_='unique')
        for column in ['normalized_name','rfc','email','street_number','colony_id','photo_filename','created_by','registered_by_workshop_id','created_at']: batch.drop_column(column)
    for table in ['colonies','postal_codes','municipalities','states']: op.drop_table(table)
    roles = bind.execute(sa.text('SELECT id,system_code,workshop_id FROM roles ORDER BY workshop_id')).mappings().all()
    originals = {}
    for role in roles:
        if role['system_code'] not in originals: originals[role['system_code']] = role['id']
        original = originals[role['system_code']]
        if role['id'] != original:
            bind.execute(sa.text('UPDATE users SET role=:new WHERE role=:old'), dict(new=original, old=role['id']))
            bind.execute(sa.text('UPDATE role_permissions SET role=:new WHERE role=:old'), dict(new=original, old=role['id']))
            bind.execute(sa.text('DELETE FROM roles WHERE id=:id'), dict(id=role['id']))
    with op.batch_alter_table('roles') as batch:
        batch.drop_constraint('fk_roles_workshop_id_workshops', type_='foreignkey')
        batch.drop_constraint('uq_roles_workshop_name', type_='unique')
        batch.drop_constraint('uq_roles_workshop_code', type_='unique')
        batch.drop_constraint('ck_roles_status', type_='check')
        batch.drop_index('ix_roles_workshop_id')
        for column in ['workshop_id','system_code','normalized_name','description','status']: batch.drop_column(column)
        batch.create_unique_constraint('uq_roles_name', ['name'])
