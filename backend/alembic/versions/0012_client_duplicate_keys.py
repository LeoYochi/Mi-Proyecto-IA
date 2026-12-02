"""Indexar las coincidencias normalizadas de fichas por taller."""
import re
import unicodedata
from hashlib import sha256

from alembic import op
import sqlalchemy as sa

revision = '0012_client_duplicate_keys'
down_revision = '0011_effective_role_permissions'
branch_labels = None
depends_on = None

KEYS = ('name_key', 'email_key', 'phone_key')


def upgrade():
    for column in KEYS:
        op.add_column('clients', sa.Column(column, sa.String(64), nullable=True))

    bind = op.get_bind()
    last_id = None
    while True:
        query = 'SELECT id, name, email, phone FROM clients'
        if last_id is not None:
            query += ' WHERE id > :last_id'
        rows = bind.execute(sa.text(query + ' ORDER BY id LIMIT 500'), {'last_id': last_id}).all()
        if not rows:
            break
        values = []
        for row in rows:
            name = ' '.join(unicodedata.normalize('NFKC', row.name).split()).casefold()
            normalized = (name, row.email.casefold(), re.sub(r'\D', '', row.phone))
            values.append({'id': row.id, **{
                key: sha256(value.encode()).hexdigest() for key, value in zip(KEYS, normalized)
            }})
        bind.execute(sa.text(
            'UPDATE clients SET name_key=:name_key, email_key=:email_key, phone_key=:phone_key WHERE id=:id'
        ), values)
        last_id = rows[-1].id

    with op.batch_alter_table('clients') as batch:
        for column in KEYS:
            batch.alter_column(column, existing_type=sa.String(64), nullable=False)
            batch.create_index('ix_clients_workshop_' + column, ['workshop_id', column])


def downgrade():
    with op.batch_alter_table('clients') as batch:
        for column in KEYS:
            batch.drop_index('ix_clients_workshop_' + column)
            batch.drop_column(column)
