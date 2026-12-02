"""Exigir correo y teléfono en las fichas de clientes existentes y nuevas."""
from alembic import op
import sqlalchemy as sa


revision = '0008_client_required_contact'
down_revision = '0007_workshop_status'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    rows = bind.execute(sa.text("""
        SELECT id, email, phone FROM clients
        WHERE email IS NULL OR TRIM(email) = '' OR phone IS NULL OR TRIM(phone) = ''
    """)).mappings().all()
    # Se preserva cada registro: los datos históricos ausentes reciben un marcador
    # único que deja clara su corrección pendiente sin eliminar ni sustituir datos reales.
    for row in rows:
        values = {}
        if not row['email'] or not row['email'].strip():
            values['email'] = f"cliente-{row['id']}@pendiente.local"
        if not row['phone'] or not row['phone'].strip():
            values['phone'] = f"pendiente-{row['id']}"
        if values:
            values['id'] = row['id']
            bind.execute(sa.text("""
                UPDATE clients SET
                    email = COALESCE(:email, email),
                    phone = COALESCE(:phone, phone)
                WHERE id = :id
            """), {'email': values.get('email'), 'phone': values.get('phone'), 'id': row['id']})
    with op.batch_alter_table('clients') as batch:
        batch.alter_column('email', existing_type=sa.String(254), nullable=False)
        batch.alter_column('phone', existing_type=sa.String(20), nullable=False)


def downgrade():
    with op.batch_alter_table('clients') as batch:
        batch.alter_column('phone', existing_type=sa.String(20), nullable=True)
        batch.alter_column('email', existing_type=sa.String(254), nullable=True)
