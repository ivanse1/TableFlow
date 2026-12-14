from types import SimpleNamespace
from datetime import datetime

import pytest
from fastapi import HTTPException
from sqlalchemy import delete
from sqlalchemy.orm import Session

from db_models import ReservationDB
from models import ReservationUpdate
from routers.reservations import update_reservation

from sqlalchemy.exc import OperationalError

from services.reservations import get_locked_reservation


@pytest.fixture
def committed_reservation_id(test_engine):
    with Session(test_engine) as session:
        reservation = ReservationDB(
            guest_name="Transaction Test",
            guest_count=2,
            starts_at=datetime.fromisoformat(
                "2026-11-04T18:00:00+02:00"
            ),
            ends_at=datetime.fromisoformat(
                "2026-11-04T19:00:00+02:00"
            ),
        )

        session.add(reservation)
        session.flush()

        reservation_id = reservation.id
        session.commit()

    try:
        yield reservation_id
    finally:
        with test_engine.begin() as connection:
            connection.execute(
                delete(ReservationDB).where(
                    ReservationDB.id == reservation_id
                )
            )


def test_patch_validates_against_latest_reservation(
    test_engine,
    committed_reservation_id,
):
    reservation_id = committed_reservation_id

    with Session(test_engine) as stale_session:
        stale_reservation = stale_session.get(
            ReservationDB,
            reservation_id,
        )

        assert stale_reservation is not None
        assert stale_reservation.ends_at == datetime.fromisoformat(
            "2026-11-04T19:00:00+02:00"
        )

        with Session(test_engine) as fresh_session:
            update_reservation(
                reservation_id=reservation_id,
                version=1,
                update_data=ReservationUpdate(
                    ends_at=datetime.fromisoformat(
                        "2026-11-04T18:30:00+02:00"
                    )
                ),
                session=fresh_session,
                account=SimpleNamespace(restaurant_id=1),
            )

        with pytest.raises(HTTPException) as error:
            update_reservation(
                reservation_id=reservation_id,
                version=2,
                update_data=ReservationUpdate(
                    starts_at=datetime.fromisoformat(
                        "2026-11-04T18:45:00+02:00"
                    )
                ),
                session=stale_session,
                account=SimpleNamespace(restaurant_id=1),
            )

        assert error.value.status_code == 422

    with Session(test_engine) as verification_session:
        reservation = verification_session.get(
            ReservationDB,
            reservation_id,
        )

        assert reservation.starts_at == datetime.fromisoformat(
            "2026-11-04T18:00:00+02:00"
        )
        assert reservation.ends_at == datetime.fromisoformat(
            "2026-11-04T18:30:00+02:00"
        )


def test_reservation_lock_blocks_another_writer(
    test_engine,
    committed_reservation_id,
):
    reservation_id = committed_reservation_id

    with Session(test_engine) as first_session:
        reservation = get_locked_reservation(
            first_session,
            reservation_id,
            1,
        )

        assert reservation is not None

        with Session(test_engine) as second_session:
            with pytest.raises(OperationalError) as error:
                second_session.get(
                    ReservationDB,
                    reservation_id,
                    with_for_update={"nowait": True},
                    populate_existing=True,
                )

            assert error.value.orig.sqlstate == "55P03"        