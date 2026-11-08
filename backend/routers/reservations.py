from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from dependencies import get_db
from db_models import ReservationDB
from models import (
    ReservationCreate,
    ReservationResponse,
    ReservationUpdate,
)
from services.reservations import (
    find_reservation_conflict,
    get_locked_tables,
    get_locked_reservation
)

router = APIRouter(
    prefix="/api/reservations",
    tags=["Reservations"],
)

def to_reservation_response(
    reservation: ReservationDB,
) -> ReservationResponse:
    return ReservationResponse(
        id=reservation.id,
        guest_name=reservation.guest_name,
        guest_count=reservation.guest_count,
        starts_at=reservation.starts_at,
        ends_at=reservation.ends_at,
        table_ids=[table.id for table in reservation.tables],
    )



@router.get("", response_model=list[ReservationResponse])
def get_reservations(
    session: Annotated[Session, Depends(get_db)],
):
    statement = select(ReservationDB).order_by(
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
):
    if reservation_data.ends_at <= reservation_data.starts_at:
        raise HTTPException(
            status_code=422,
            detail="End time must be after start time.",
        )

    table_ids = reservation_data.table_ids

    if len(table_ids) != len(set(table_ids)):
        raise HTTPException(
            status_code=422,
            detail="Duplicate table IDs.",
        )

    tables = get_locked_tables(session, table_ids)

    if len(tables) != len(table_ids):
        raise HTTPException(
            status_code=404,
            detail="One or more tables not found.",
        )

    conflict = find_reservation_conflict(
        session,
        table_ids,
        reservation_data.starts_at,
        reservation_data.ends_at,
    )

    if conflict is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Conflict with reservation {conflict.id}.",
        )

    reservation = ReservationDB(
        guest_name=reservation_data.guest_name,
        guest_count=reservation_data.guest_count,
        starts_at=reservation_data.starts_at,
        ends_at=reservation_data.ends_at,
    )

    reservation.tables = tables

    session.add(reservation)

    try:
        session.commit()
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
    update_data: ReservationUpdate,
    session: Annotated[Session, Depends(get_db)],
):
    reservation = get_locked_reservation(
        session,
        reservation_id,
    )

    if reservation is None:
        raise HTTPException(
            status_code=404,
            detail="Reservation not found.",
        )

    changes = update_data.model_dump(exclude_unset=True)

    if any(value is None for value in changes.values()):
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

    current_table_ids = [
        table.id
        for table in reservation.tables
    ]

    if "table_ids" in changes:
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

    conflict = find_reservation_conflict(
        session,
        table_ids,
        new_start,
        new_end,
        exclude_reservation_id=reservation_id,
    )

    if conflict is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Conflict with reservation {conflict.id}.",
        )

    for field in (
        "guest_name",
        "guest_count",
        "starts_at",
        "ends_at",
    ):
        if field in changes:
            setattr(reservation, field, changes[field])

    if "table_ids" in changes:
        reservation.tables = tables

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise

    session.refresh(reservation)

    return to_reservation_response(reservation)


@router.delete("/{reservation_id}", status_code=204)
def delete_reservation(
    reservation_id: int,
    session: Annotated[Session, Depends(get_db)],
):
    reservation = get_locked_reservation(
        session,
        reservation_id,
    )

    if reservation is None:
        raise HTTPException(
            status_code=404,
            detail="Reservation not found.",
        )

    table_ids = [
        table.id
        for table in reservation.tables
    ]

    get_locked_tables(session, table_ids)

    session.delete(reservation)

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise