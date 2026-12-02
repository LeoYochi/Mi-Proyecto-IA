from logging.config import fileConfig
from alembic import context
from app.database import engine, database_url
from app.models import Base

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name, disable_existing_loggers=False)
target_metadata = Base.metadata

def offline():
    context.configure(url=database_url, target_metadata=target_metadata,
                      literal_binds=True, dialect_opts={'paramstyle': 'named'},
                      compare_type=True)
    with context.begin_transaction(): context.run_migrations()

def online():
    # connection permite pruebas de migración sin cambiar la URL productiva.
    connection = config.attributes.get('connection')
    if connection is not None:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction(): context.run_migrations()
    else:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
            with context.begin_transaction(): context.run_migrations()

if context.is_offline_mode(): offline()
else: online()
