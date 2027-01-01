"""Create the isolated hosted simulator schema tables."""

from alembic import op

from disasterops.hosting.schema_v1 import gate, metadata

revision = "0001_hosted_simulator"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    metadata.create_all(connection, checkfirst=False)
    connection.execute(gate.insert().values(id=1))


def downgrade():
    raise RuntimeError("Restore an approved database backup to reverse this migration")
