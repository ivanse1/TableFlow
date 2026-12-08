"""Store the restaurant's standard booking duration."""

from alembic import op
from sqlalchemy import Column, Integer

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "restaurants",
        Column("default_booking_minutes", Integer, server_default="120", nullable=False),
    )


def downgrade():
    op.drop_column("restaurants", "default_booking_minutes")
