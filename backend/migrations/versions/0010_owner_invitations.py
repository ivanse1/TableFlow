"""Allow owners to set their first password through an invitation."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("staff_accounts", "password_hash", nullable=True)
    op.add_column("staff_accounts", sa.Column("invitation_hash", sa.String(64)))
    op.add_column("staff_accounts", sa.Column("invitation_expires_at", sa.DateTime(timezone=True)))
    op.create_unique_constraint("uq_staff_accounts_invitation_hash", "staff_accounts", ["invitation_hash"])


def downgrade():
    op.drop_constraint("uq_staff_accounts_invitation_hash", "staff_accounts", type_="unique")
    op.drop_column("staff_accounts", "invitation_expires_at")
    op.drop_column("staff_accounts", "invitation_hash")
    op.alter_column("staff_accounts", "password_hash", nullable=False)
