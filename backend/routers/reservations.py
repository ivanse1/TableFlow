from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from dependencies import get_db
from routers.events import commit_and_notify
from routers.auth import CurrentAccount
from db_models import ReservationDB, RestaurantDB
from services.opening_hours import within_opening_hours
from models import (
    ReservationCreate,
    ReservationResponse,
    ReservationUpdate,
    ReservationStatusUpdate,
)
from services.reservations import (
    find_reservation_conflict,
    get_locked_tables,
    get_locked_reservation
)

OPTIONAL_DETAILS = ("guest_email", "guest_phone", "internal_notes", "source")

router = APIRouter(
    prefix="/api/reservations",
    tags=["Reservations"],
)

def check_version(reservation: ReservationDB, version: int) -> None:
    if reservation.version != version:
        raise HTTPException(
            status_code=409,
            detail="This reservation has changed. Reload the latest data and review it before retrying.",
        )


def require_opening_hours(
    session: Session, restaurant_id: int, starts_at: datetime, ends_at: datetime,
) -> None:
    restaurant = session.get(RestaurantDB, restaurant_id)
    if not within_opening_hours(restaurant, starts_at, ends_at):
        raise HTTPException(422, "Reservation must fit within restaurant opening hours.")


def to_reservation_response(
    reservation: ReservationDB,
) -> ReservationResponse:
    return ReservationResponse(
        id=reservation.id,
        version=reservation.version,
        guest_name=reservation.guest_name,
        guest_email=reservation.guest_email,
        guest_phone=reservation.guest_phone,
        internal_notes=reservation.internal_notes,
        source=reservation.source,
        status=reservation.status,
        arrived_at=reservation.arrived_at,
        departed_at=reservation.departed_at,
        status_history=reservation.status_history,
        guest_count=reservation.guest_count,
        starts_at=reservation.starts_at,
        ends_at=reservation.ends_at,
        table_ids=[table.id for table in reservation.tables],
    )



@router.get("", response_model=list[ReservationResponse])
def get_reservations(
    session: Annotated[Session, Depends(get_db)],
    account: CurrentAccount,
):
    statement = select(ReservationDB).where(
        ReservationDB.restaurant_id == account.restaurant_id
    ).order_by(
        ReservationDB.starts_at
    )

    reservations = session.scalars(statement).all()

    return [
        to_reservation_response(reservation)
        for reservation in reservations
    ]


@router.post(
    "",
    response_model=ReservationResponse,
    status_code=201,
)
def create_reservation(
    reservation_data: ReservationCreate,
    session: Annotated[Session, Depends(get_db)],
    account: CurrentAccount,
):
    if reservation_data.ends_at <= reservation_data.starts_at:
        raise HTTPException(
            status_code=422,
            detail="End time must be after start time.",
        )

    require_opening_hours(session, account.restaurant_id, reservation_data.starts_at, reservation_data.ends_at)
    table_ids = reservation_data.table_ids

    if len(table_ids) != len(set(table_ids)):
        raise HTTPException(
            status_code=422,
            detail="Duplicate table IDs.",
        )

    tables = get_locked_tables(session, table_ids, account.restaurant_id)

    if len(tables) != len(table_ids) or any(table.retired_at is not None for table in tables):
        raise HTTPException(
            status_code=404,
            detail="One or more tables not found.",
        )

    conflict = find_reservation_conflict(
        session,
        table_ids,
        reservation_data.starts_at,
        reservation_data.ends_at,
        restaurant_id=account.restaurant_id,
    )

    if conflict is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Conflict with reservation {conflict.id}.",
        )

    reservation = ReservationDB(
        restaurant_id=account.restaurant_id,
        guest_name=reservation_data.guest_name,
        guest_count=reservation_data.guest_count,
        **reservation_data.model_dump(include=set(OPTIONAL_DETAILS)),
        starts_at=reservation_data.starts_at,
        ends_at=reservation_data.ends_at,
    )

    reservation.tables = tables

    session.add(reservation)

    try:
        commit_and_notify(session, account.restaurant_id)
    except IntegrityError:
        session.rollback()
        raise

    session.refresh(reservation)

    return to_reservation_response(reservation)


@router.patch(
    "/{reservation_id}",
    response_model=ReservationResponse,
)
def update_reservation(
    reservation_id: int,
    version: Annotated[int, Query(ge=1)],
    update_data: ReservationUpdate,
    session: Annotated[Session, Depends(get_db)],
    account: CurrentAccount,
):
    reservation = get_locked_reservation(
        session,
        reservation_id,
        account.restaurant_id,
    )

    if reservation is None:
        raise HTTPException(
            status_code=404,
            detail="Reservation not found.",
        )

    check_version(reservation, version)

    if reservation.status in {"departed", "cancelled", "no_show"}:
        raise HTTPException(status_code=409, detail="This reservation is closed.")

    changes = update_data.model_dump(exclude_unset=True)

    if any(value is None for field, value in changes.items() if field not in OPTIONAL_DETAILS):
        raise HTTPException(
            status_code=422,
            detail="Null values are not allowed.",
        )

    new_start = changes.get("starts_at", reservation.starts_at)
    new_end = changes.get("ends_at", reservation.ends_at)

    if new_end <= new_start:
        raise HTTPException(
            status_code=422,
            detail="End time must be after start time.",
        )

    if new_start != reservation.starts_at or new_end != reservation.ends_at:
        require_opening_hours(session, account.restaurant_id, new_start, new_end)

    current_table_ids = [
        table.id
        for table in reservation.tables
    ]

    replacement = update_data.replace_table
    if replacement is not None:
        if account.role not in {"owner", "manager"}:
            raise HTTPException(403, "Replacing a table in the floor editor requires a manager or owner.")
        if "table_ids" in changes:
            raise HTTPException(422, "Send either a table replacement or a list of tables.")
        if replacement.source_id not in current_table_ids or replacement.target_id in current_table_ids:
            raise HTTPException(409, "Table assignments changed. Refresh and try again.")
        table_ids = [
            replacement.target_id if table_id == replacement.source_id else table_id
            for table_id in current_table_ids
        ]
    elif "table_ids" in changes:
        table_ids = changes["table_ids"]
    else:
        table_ids = current_table_ids

    if len(table_ids) != len(set(table_ids)):
        raise HTTPException(
            status_code=422,
            detail="Duplicate table IDs.",
        )

    affected_table_ids = sorted(
        set(current_table_ids) | set(table_ids)
    )

    locked_tables = get_locked_tables(
        session,
        affected_table_ids,
        account.restaurant_id,
    )

    tables_by_id = {
        table.id: table
        for table in locked_tables
    }

    if any(
        table_id not in tables_by_id
        for table_id in table_ids
    ):
        raise HTTPException(
            status_code=404,
            detail="One or more tables not found.",
        )

    tables = [
        tables_by_id[table_id]
        for table_id in table_ids
    ]

    time_changed = new_start != reservation.starts_at or new_end != reservation.ends_at
    if any(table.retired_at is not None and (time_changed or table.id not in current_table_ids) for table in tables):
        raise HTTPException(409, "Choose an active table.")
    if replacement is not None and sum(table.capacity for table in tables) < changes.get("guest_count", reservation.guest_count):
        raise HTTPException(422, "The selected tables do not have enough seats.")

    conflict = find_reservation_conflict(
        session,
        table_ids,
        new_start,
        new_end,
        exclude_reservation_id=reservation_id,
        restaurant_id=account.restaurant_id,
    )

    if conflict is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Conflict with reservation {conflict.id}.",
        )

    for field in (
        *OPTIONAL_DETAILS,
        "guest_name",
        "guest_count",
        "starts_at",
        "ends_at",
    ):
        if field in changes:
            setattr(reservation, field, changes[field])

    if replacement is not None or "table_ids" in changes:
        reservation.tables = tables

    reservation.version += 1
    try:
        commit_and_notify(session, account.restaurant_id)
    except IntegrityError:
        session.rollback()
        raise

    session.refresh(reservation)

    return to_reservation_response(reservation)


def record_status(reservation: ReservationDB, status: str, now: datetime) -> None:
    reservation.version += 1
    previous = reservation.status
    if status == "arrived" and previous == "scheduled":
        reservation.arrived_at = now
    if status == "departed":
        reservation.departed_at = now
    if status in {"scheduled", "arrived"}:
        reservation.departed_at = None
    if status == "scheduled":
        reservation.arrived_at = None

    reservation.status = status
    reservation.status_history = [
        *reservation.status_history,
        {"previous_status": previous, "status": status, "changed_at": now.isoformat()},
    ]


@router.patch("/{reservation_id}/status", response_model=ReservationResponse)
def update_reservation_status(
    reservation_id: int,
    version: Annotated[int, Query(ge=1)],
    data: ReservationStatusUpdate,
    session: Annotated[Session, Depends(get_db)],
    account: CurrentAccount,
):
    reservation = get_locked_reservation(session, reservation_id, account.restaurant_id)
    if reservation is None:
        raise HTTPException(status_code=404, detail="Reservation not found.")

    check_version(reservation, version)

    allowed = {
        "scheduled": {"arrived", "cancelled", "no_show"},
        "arrived": {"departed", "scheduled"},
        "departed": {"arrived"},
        "no_show": {"scheduled"},
    }
    if data.status != reservation.status:
        if data.status not in allowed.get(reservation.status, set()):
            raise HTTPException(status_code=409, detail="Invalid status transition.")

        table_ids = [table.id for table in reservation.tables]
        tables = get_locked_tables(session, table_ids, account.restaurant_id)
        if data.status in {"scheduled", "arrived"} and any(table.retired_at is not None for table in tables):
            raise HTTPException(409, "This reservation is assigned to a retired table.")
        now = datetime.now(UTC)

        if data.status == "no_show" and now < reservation.starts_at:
            raise HTTPException(status_code=409, detail="The reservation has not started.")

        if reservation.status in {"departed", "no_show"}:
            conflict = find_reservation_conflict(
                session, table_ids, reservation.starts_at, reservation.ends_at,
                exclude_reservation_id=reservation.id,
                restaurant_id=account.restaurant_id,
            )
            if conflict is not None:
                raise HTTPException(status_code=409, detail="The reserved time has been booked again.")

        record_status(reservation, data.status, now)
        commit_and_notify(session, account.restaurant_id)
        session.refresh(reservation)

    return to_reservation_response(reservation)


@router.delete("/{reservation_id}", status_code=204)
def delete_reservation(
    reservation_id: int,
    version: Annotated[int, Query(ge=1)],
    session: Annotated[Session, Depends(get_db)],
    account: CurrentAccount,
):
    reservation = get_locked_reservation(
        session,
        reservation_id,
        account.restaurant_id,
    )

    if reservation is None:
        raise HTTPException(
            status_code=404,
            detail="Reservation not found.",
        )

    check_version(reservation, version)

    table_ids = [
        table.id
        for table in reservation.tables
    ]

    get_locked_tables(session, table_ids, account.restaurant_id)

    if reservation.status == "cancelled":
        return
    if reservation.status != "scheduled":
        raise HTTPException(status_code=409, detail="This reservation cannot be cancelled.")

    record_status(reservation, "cancelled", datetime.now(UTC))

    try:
        commit_and_notify(session, account.restaurant_id)
    except IntegrityError:
        session.rollback()
        raise