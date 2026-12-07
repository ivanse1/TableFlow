"""Store weekly restaurant opening hours."""

from alembic import op
from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("restaurants", Column("opening_hours", JSONB, nullable=True))


def downgrade():
    op.drop_column("restaurants", "opening_hours")
