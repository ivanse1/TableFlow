"""Store the restaurant time zone."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "restaurants",
        sa.Column("time_zone", sa.String(100), server_default="Europe/Helsinki", nullable=False),
    )


def downgrade():
    op.drop_column("restaurants", "time_zone")
