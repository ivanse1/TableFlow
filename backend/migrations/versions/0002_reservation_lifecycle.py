"""Record reservation lifecycle events and actual visit times."""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE reservations
        DROP CONSTRAINT reservations_status_check,
        ADD CONSTRAINT reservations_status_check
            CHECK (status IN ('scheduled', 'arrived', 'departed', 'cancelled', 'no_show')),
        ADD COLUMN arrived_at TIMESTAMPTZ,
        ADD COLUMN departed_at TIMESTAMPTZ,
        ADD COLUMN status_history JSONB NOT NULL DEFAULT '[]'::jsonb
    """)


def downgrade():
    raise NotImplementedError("Downgrading would discard reservation history.")
