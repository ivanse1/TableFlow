from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from db_models import ReservationDB, RestaurantTableDB


def find_reservation_conflict(
    session: Session,
    table_ids: list[int],
    starts_at: datetime,
    ends_at: datetime,
    exclude_reservation_id: int | None = None,
    *,
    restaurant_id: int,
):
    if not table_ids:
        return None

    statement = (
        select(ReservationDB)
        .join(ReservationDB.tables)
        .where(
            RestaurantTableDB.id.in_(table_ids),
            RestaurantTableDB.restaurant_id == restaurant_id,
            ReservationDB.restaurant_id == restaurant_id,
            ReservationDB.status.in_(("scheduled", "arrived")),
            ReservationDB.starts_at < ends_at,
            ReservationDB.ends_at > starts_at,
        )
    )

    if exclude_reservation_id is not None:
        statement = statement.where(
            ReservationDB.id != exclude_reservation_id
        )

    return session.scalars(statement.limit(1)).first()


def get_locked_tables(
    session: Session,
    table_ids: list[int],
    restaurant_id: int,
) -> list[RestaurantTableDB]:
    if not table_ids:
        return []

    statement = (
        select(RestaurantTableDB)
        .where(
            RestaurantTableDB.id.in_(table_ids),
            RestaurantTableDB.restaurant_id == restaurant_id,
        )
        .order_by(RestaurantTableDB.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    return list(session.scalars(statement).all())


def get_locked_reservation(
    session: Session,
    reservation_id: int,
    restaurant_id: int,
) -> ReservationDB | None:
    statement = (
        select(ReservationDB)
        .where(
            ReservationDB.id == reservation_id,
            ReservationDB.restaurant_id == restaurant_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    return session.scalars(statement).one_or_none()