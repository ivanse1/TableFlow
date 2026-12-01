"""Store revocable staff sessions."""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE staff_sessions (
            token_hash VARCHAR(64) PRIMARY KEY,
            account_id INTEGER NOT NULL REFERENCES staff_accounts(id) ON DELETE CASCADE,
            expires_at TIMESTAMPTZ NOT NULL
        )
    """)
    op.create_index("ix_staff_sessions_account_id", "staff_sessions", ["account_id"])


def downgrade():
    op.drop_table("staff_sessions")
