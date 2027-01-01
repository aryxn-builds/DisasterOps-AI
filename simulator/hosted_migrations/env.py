import os

from alembic import context
from sqlalchemy import text

from disasterops.hosting.database import neon_engine


def migrate(connection):
    connection.execute(text("CREATE SCHEMA IF NOT EXISTS simulator"))
    connection.commit()
    context.configure(connection=connection, version_table_schema="simulator")
    with context.begin_transaction():
        context.run_migrations()


supplied_connection = context.config.attributes.get("connection")
if context.is_offline_mode():
    raise RuntimeError("Run hosted migrations using a direct database connection")
if supplied_connection is not None:
    migrate(supplied_connection)
else:
    engine = neon_engine(os.environ.get("MIGRATION_DATABASE_URL", ""), migration=True)
    try:
        with engine.connect() as connection:
            migrate(connection)
    finally:
        engine.dispose()
