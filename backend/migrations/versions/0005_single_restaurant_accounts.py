"""Require one restaurant and role per staff account."""

from alembic import op
from sqlalchemy import text

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("LOCK TABLE staff_accounts, restaurant_memberships IN ACCESS EXCLUSIVE MODE")
    ambiguous_account = op.get_bind().scalar(text("""
        SELECT a.id
        FROM staff_accounts a
        LEFT JOIN restaurant_memberships m ON m.account_id = a.id
        GROUP BY a.id
        HAVING count(m.account_id) <> 1
        LIMIT 1
    """))
    if ambiguous_account is not None:
        raise RuntimeError("Every existing account must have exactly one restaurant membership.")

    op.execute("""
        ALTER TABLE staff_accounts
        ADD COLUMN restaurant_id INTEGER REFERENCES restaurants(id),
        ADD COLUMN role VARCHAR(16),
        ADD CONSTRAINT valid_staff_role CHECK (role IN ('owner', 'manager', 'staff'))
    """)
    op.execute("""
        UPDATE staff_accounts a
        SET restaurant_id = m.restaurant_id, role = m.role
        FROM restaurant_memberships m
        WHERE m.account_id = a.id
    """)
    op.alter_column("staff_accounts", "restaurant_id", nullable=False)
    op.alter_column("staff_accounts", "role", nullable=False)
    op.create_index("ix_staff_accounts_restaurant_id", "staff_accounts", ["restaurant_id"])


def downgrade():
    raise NotImplementedError("Reverting the account model requires an explicit migration.")
