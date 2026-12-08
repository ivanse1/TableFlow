"""Add optional contact details, staff notes and reservation source."""

from alembic import op
from sqlalchemy import Column, String

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("reservations", Column("guest_email", String(254), nullable=True))
    op.add_column("reservations", Column("guest_phone", String(40), nullable=True))
    op.add_column("reservations", Column("internal_notes", String(1000), nullable=True))
    op.add_column("reservations", Column("source", String(20), nullable=True))


def downgrade():
    op.drop_column("reservations", "source")
    op.drop_column("reservations", "internal_notes")
    op.drop_column("reservations", "guest_phone")
    op.drop_column("reservations", "guest_email")
