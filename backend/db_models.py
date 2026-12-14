from sqlalchemy import Integer, Float, DateTime, ForeignKey, String, UniqueConstraint, CheckConstraint, Identity, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from datetime import datetime
from sqlalchemy.dialects.postgresql import JSONB


class Base(DeclarativeBase):
    pass


class RestaurantDB(Base):
    __tablename__ = "restaurants"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(String(500))
    time_zone: Mapped[str] = mapped_column(String(100), server_default="Europe/Helsinki")
    max_online_party_size: Mapped[int | None] = mapped_column(Integer)
    default_booking_minutes: Mapped[int] = mapped_column(Integer, server_default="120")
    opening_hours: Mapped[list[dict[str, str] | None] | None] = mapped_column(JSONB)


class RestaurantTableDB(Base):
    __tablename__ = "restaurant_tables"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "number", name="uq_restaurant_tables_restaurant_number"),
    )

    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id"), server_default="1", index=True
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    capacity: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    x: Mapped[float] = mapped_column(
        Float,
        nullable=False
    )

    y: Mapped[float] = mapped_column(
        Float,
        nullable=False
    )

    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    reservations: Mapped[list["ReservationDB"]] = relationship(
        secondary="reservation_tables",
        back_populates="tables",
    )


class ReservationDB(Base):
    __tablename__ = "reservations"

    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id"), server_default="1", index=True
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    status: Mapped[str] = mapped_column(String(16), server_default="scheduled")
    arrived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    departed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status_history: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, server_default="[]"
    )

    guest_email: Mapped[str | None] = mapped_column(String(254))
    guest_phone: Mapped[str | None] = mapped_column(String(40))
    internal_notes: Mapped[str | None] = mapped_column(String(1000))
    source: Mapped[str | None] = mapped_column(String(20))
    version: Mapped[int] = mapped_column(Integer, server_default="1")
    guest_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    guest_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    ends_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )    

    tables: Mapped[list["RestaurantTableDB"]] = relationship(
        secondary="reservation_tables",
        back_populates="reservations",
    )


class ReservationTableDB(Base):
    __tablename__ = "reservation_tables"

    reservation_id: Mapped[int] = mapped_column(
        ForeignKey("reservations.id", ondelete="CASCADE"),
        primary_key=True,
    )

    table_id: Mapped[int] = mapped_column(
        ForeignKey("restaurant_tables.id"),
        primary_key=True,
    )

class StaffAccountDB(Base):
    __tablename__ = "staff_accounts"
    __table_args__ = (
        CheckConstraint(
            "role IN ('owner', 'manager', 'staff')",
            name="valid_staff_role",
        ),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str | None] = mapped_column(Text)
    invitation_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    invitation_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_change_required: Mapped[bool] = mapped_column(server_default="true")
    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id"), index=True
    )
    role: Mapped[str] = mapped_column(String(16))


class RestaurantMembershipDB(Base):
    """Legacy data retained from revision 0004."""

    __tablename__ = "restaurant_memberships"
    __table_args__ = (
        CheckConstraint(
            "role IN ('owner', 'manager', 'staff')",
            name="valid_membership_role",
        ),
    )

    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id"), primary_key=True
    )
    account_id: Mapped[int] = mapped_column(
        ForeignKey("staff_accounts.id"), primary_key=True, index=True
    )
    role: Mapped[str] = mapped_column(String(16))


class StaffSessionDB(Base):
    __tablename__ = "staff_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("staff_accounts.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
