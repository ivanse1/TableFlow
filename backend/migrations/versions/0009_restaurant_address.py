"""Store confirmed restaurant addresses."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("restaurants", sa.Column("address", sa.String(500), nullable=True))


def downgrade():
    op.drop_column("restaurants", "address")
