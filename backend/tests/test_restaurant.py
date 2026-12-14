import pytest

from db_models import RestaurantDB, RestaurantTableDB, StaffAccountDB
from onboard_restaurant import hash_password


@pytest.mark.anyio
async def test_opening_hours_are_validated_and_scoped(client, db_session, monkeypatch):
    from main import app
    from routers.auth import current_account

    monkeypatch.delitem(app.dependency_overrides, current_account)
    other = RestaurantDB(name="Other restaurant")
    password = "test-manager-password"
    account = StaffAccountDB(
        email="schedule@example.com", role="manager", restaurant_id=1,
        password_hash=hash_password(password), password_change_required=False,
    )
    db_session.add_all([other, account])
    db_session.commit()
    path = "/api/restaurant/opening-hours"
    origin = {"Origin": "http://127.0.0.1:5173"}
    assert (await client.get(path)).status_code == 401
    login = await client.post("/api/auth/browser-login", headers=origin, json={
        "email": account.email, "password": password,
    })
    assert login.status_code == 204
    assert (await client.get(path)).json() == {"days": None, "default_booking_minutes": 120, "max_online_party_size": None}

    days = [None] * 6 + [{"opens_at": "18:00", "closes_at": "02:00", "last_seating_at": "00:30"}]
    assert (await client.put(path, headers=origin, json={"days": days[:6]})).status_code == 422
    invalid_day = [None] * 6 + [{"opens_at": "18:00", "closes_at": "18:00"}]
    assert (await client.put(path, headers=origin, json={"days": invalid_day})).status_code == 422
    assert (await client.put(path, headers=origin, json={"days": days, "restaurant_id": other.id})).status_code == 422
    assert (await client.put(path, json={"days": days})).status_code == 403
    invalid_cutoff = [None] * 6 + [{**days[-1], "last_seating_at": "02:00"}]
    assert (await client.put(path, headers=origin, json={"days": invalid_cutoff})).status_code == 422
    assert (await client.put(path, headers=origin, json={"days": days, "default_booking_minutes": 0})).status_code == 422
    response = await client.put(path, headers=origin, json={"days": days, "default_booking_minutes": 90})
    assert response.status_code == 200
    assert (await client.get(path)).json() == {"days": days, "default_booking_minutes": 90, "max_online_party_size": None}
    assert db_session.get(RestaurantDB, other.id).opening_hours is None

    limit_path = "/api/restaurant/online-party-size"
    assert (await client.patch(limit_path, headers=origin, json={"max_online_party_size": 0})).status_code == 422
    assert (await client.patch(limit_path, headers=origin, json={"max_online_party_size": "6"})).status_code == 422
    assert (await client.patch(limit_path, headers=origin, json={"max_online_party_size": 6, "restaurant_id": other.id})).status_code == 422
    assert (await client.patch(limit_path, headers=origin, json={"max_online_party_size": 6})).status_code == 200
    assert (await client.get(path)).json() == {"days": days, "default_booking_minutes": 90, "max_online_party_size": 6}
    assert db_session.get(RestaurantDB, other.id).max_online_party_size is None
    assert (await client.patch(limit_path, headers=origin, json={"max_online_party_size": None})).status_code == 200
    assert (await client.get(path)).json()["max_online_party_size"] is None

    account.role = "staff"
    db_session.commit()
    assert (await client.get(path)).json() == {"days": days, "default_booking_minutes": 90, "max_online_party_size": None}
    assert (await client.put(path, headers=origin, json={"days": [None] * 7})).status_code == 403
    assert (await client.patch(limit_path, headers=origin, json={"max_online_party_size": 6})).status_code == 403

    table = RestaurantTableDB(restaurant_id=1, number=1, capacity=4, x=0, y=0)
    db_session.add(table)
    db_session.commit()
    # Sunday is the opening day. Monday after midnight is still within its shift.
    booking = {"guest_name": "Guest", "guest_count": 2, "table_ids": [table.id],
               "starts_at": "2026-12-07T00:45:00+02:00", "ends_at": "2026-12-07T02:00:00+02:00"}
    bookings = "/api/reservations"
    assert (await client.post(bookings, headers=origin, json={
        **booking, "ends_at": "2026-12-07T02:01:00+02:00",
    })).status_code == 422
    created = await client.post(bookings, headers=origin, json=booking)
    assert created.status_code == 201
    url = f"{bookings}/{created.json()['id']}"
    assert (await client.patch(url, headers=origin, params={"version": 1}, json={"ends_at": "2026-12-07T02:01:00+02:00"})).status_code == 422
    assert (await client.patch(url, headers=origin, params={"version": 1}, json={"guest_name": "Updated"})).status_code == 200
