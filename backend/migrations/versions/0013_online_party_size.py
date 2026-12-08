"""Store an optional online party size limit per restaurant."""

from alembic import op
from sqlalchemy import Column, Integer

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("restaurants", Column("max_online_party_size", Integer, nullable=True))


def downgrade():
    op.drop_column("restaurants", "max_online_party_size")
