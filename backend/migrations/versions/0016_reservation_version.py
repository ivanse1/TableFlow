"""Version reservations for optimistic concurrency control."""

from alembic import op
from sqlalchemy import Column, Integer

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("reservations", Column("version", Integer, nullable=False, server_default="1"))


def downgrade():
    op.drop_column("reservations", "version")
