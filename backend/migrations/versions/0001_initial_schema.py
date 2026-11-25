"""Create the existing TableFlow schema."""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
CREATE TABLE restaurant_tables (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    number INTEGER NOT NULL UNIQUE,
    capacity INTEGER NOT NULL CHECK (capacity > 0),
    x DOUBLE PRECISION NOT NULL,
    y DOUBLE PRECISION NOT NULL
)
""")

    op.execute("""
CREATE TABLE reservations (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    status VARCHAR(16) NOT NULL DEFAULT 'scheduled'
        CHECK (status IN ('scheduled', 'arrived', 'departed', 'cancelled')),
    guest_name VARCHAR(100) NOT NULL,
    guest_count INTEGER NOT NULL CHECK (guest_count > 0),
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT valid_reservation_time CHECK (ends_at > starts_at)
)
""")

    op.execute("""
CREATE TABLE reservation_tables (
    reservation_id INTEGER NOT NULL
        REFERENCES reservations(id) ON DELETE CASCADE,
    table_id INTEGER NOT NULL
        REFERENCES restaurant_tables(id),
    PRIMARY KEY (reservation_id, table_id)
)
""")


def downgrade():
    op.drop_table("reservation_tables")
    op.drop_table("reservations")
    op.drop_table("restaurant_tables")
