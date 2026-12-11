"""Retire tables while retaining reservation history."""

from alembic import op
from sqlalchemy import Column, DateTime

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("restaurant_tables", Column("retired_at", DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("restaurant_tables", "retired_at")
