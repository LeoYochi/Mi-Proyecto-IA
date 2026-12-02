"""M02: historial de propietarios, sin cliente directo en vehículo."""
from alembic import op
import sqlalchemy as sa
revision = '0004_cv_history'
down_revision = '0003_m02'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('vehicles') as batch:
        batch.create_unique_constraint('uq_vehicles_workshop_id', ['workshop_id', 'id'])
    op.create_table('client_vehicles',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('workshop_id', sa.Integer(), sa.ForeignKey('workshops.id'), nullable=False),
        sa.Column('client_id', sa.Integer(), nullable=False),
        sa.Column('vehicle_id', sa.Integer(), nullable=False),
        sa.Column('started_at', sa.DateTime(), nullable=False),
        sa.Column('ended_at', sa.DateTime(), nullable=True),
        sa.Column('created_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('active_vehicle_id', sa.Integer(), sa.Computed('CASE WHEN ended_at IS NULL THEN vehicle_id ELSE NULL END', persisted=True)),
        sa.ForeignKeyConstraint(['workshop_id','client_id'], ['clients.workshop_id','clients.id'], name='fk_ownership_client'),
        sa.ForeignKeyConstraint(['workshop_id','vehicle_id'], ['vehicles.workshop_id','vehicles.id'], name='fk_ownership_vehicle'),
        sa.UniqueConstraint('active_vehicle_id', name='uq_ownership_current_vehicle'),
        sa.CheckConstraint('ended_at IS NULL OR ended_at >= started_at', name='ck_ownership_dates'),
        mysql_engine='InnoDB', mysql_charset='utf8mb4', mysql_collate='utf8mb4_unicode_ci')
    for column in ['workshop_id','client_id','vehicle_id']:
        op.create_index('ix_client_vehicles_'+column, 'client_vehicles', [column])
    op.execute(sa.text('INSERT INTO client_vehicles (workshop_id,client_id,vehicle_id,started_at,ended_at,created_by) SELECT workshop_id,client_id,id,created_at,NULL,NULL FROM vehicles'))
    with op.batch_alter_table('vehicles') as batch:
        batch.drop_constraint('fk_vehicles_tenant_client', type_='foreignkey')
        batch.drop_column('client_id')


def downgrade():
    bind=op.get_bind()
    if bind.scalar(sa.text('SELECT COUNT(*) FROM client_vehicles WHERE ended_at IS NOT NULL')):
        raise RuntimeError('El downgrade perdería historial de propietarios; conservar la revisión actual')
    if bind.scalar(sa.text('SELECT COUNT(*) FROM vehicles v WHERE NOT EXISTS (SELECT 1 FROM client_vehicles r WHERE r.vehicle_id=v.id AND r.ended_at IS NULL)')):
        raise RuntimeError('Existen vehículos sin propietario vigente; resolver antes del downgrade')
    with op.batch_alter_table('vehicles') as batch:
        batch.add_column(sa.Column('client_id', sa.Integer(), nullable=True))
    op.execute(sa.text('UPDATE vehicles SET client_id=(SELECT client_id FROM client_vehicles WHERE vehicle_id=vehicles.id AND ended_at IS NULL)'))
    with op.batch_alter_table('vehicles') as batch:
        batch.alter_column('client_id', existing_type=sa.Integer(), nullable=False)
        batch.create_foreign_key('fk_vehicles_tenant_client','clients',['workshop_id','client_id'],['workshop_id','id'])
    op.drop_table('client_vehicles')
    with op.batch_alter_table('vehicles') as batch:
        batch.drop_constraint('uq_vehicles_workshop_id', type_='unique')
