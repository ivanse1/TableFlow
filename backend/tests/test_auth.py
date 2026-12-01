import pytest

from db_models import StaffAccountDB
from onboard_restaurant import hash_password


@pytest.mark.anyio
async def test_login_profile_and_logout(client, db_session, monkeypatch):
    from main import app
    from routers.auth import current_account

    monkeypatch.delitem(app.dependency_overrides, current_account)
    password = "test-only-staff-password"
    account = StaffAccountDB(
        email="staff@example.test", password_hash=hash_password(password),
        restaurant_id=1, role="staff",
    )
    db_session.add(account)
    db_session.commit()

    assert (await client.get("/api/auth/me")).status_code == 401
    wrong = await client.post("/api/auth/login", json={"email": account.email, "password": "wrong"})
    assert wrong.status_code == 401

    login = await client.post("/api/auth/login", json={"email": account.email, "password": password})
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    profile = await client.get("/api/auth/me", headers=headers)
    assert profile.json() == {
        "id": account.id, "email": account.email, "restaurant_id": 1, "role": "staff",
    }
    assert (await client.post("/api/auth/logout", headers=headers)).status_code == 204
    assert (await client.get("/api/auth/me", headers=headers)).status_code == 401


@pytest.mark.anyio
async def test_restaurant_access(client, db_session, monkeypatch):
    from db_models import RestaurantDB, RestaurantTableDB
    from main import app
    from routers.auth import current_account

    monkeypatch.delitem(app.dependency_overrides, current_account)
    assert (await client.get("/api/tables")).status_code == 401
    assert (await client.get("/api/reservations")).status_code == 401

    other = RestaurantDB(name="Other test restaurant")
    db_session.add(other)
    db_session.flush()
    foreign_table = RestaurantTableDB(
        restaurant_id=other.id, number=9, capacity=4, x=0, y=0,
    )
    db_session.add(foreign_table)
    password = "test-only-staff-password"
    account = StaffAccountDB(
        email="manager@example.test", password_hash=hash_password(password),
        restaurant_id=1, role="manager",
    )
    db_session.add(account)
    db_session.commit()

    login = await client.post("/api/auth/login", json={"email": account.email, "password": password})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    listing = await client.get("/api/tables", headers=headers)
    assert listing.status_code == 200
    assert all(table["id"] != foreign_table.id for table in listing.json())
    update = await client.patch(f"/api/tables/{foreign_table.id}", json={"capacity": 5}, headers=headers)
    assert update.status_code == 404

    booking = await client.post("/api/reservations", headers=headers, json={
        "guest_name": "Guest", "guest_count": 2, "table_ids": [foreign_table.id],
        "starts_at": "2099-01-01T10:00:00Z", "ends_at": "2099-01-01T11:00:00Z",
    })
    assert booking.status_code == 404
    account.role = "staff"
    db_session.commit()
    assert (await client.get("/api/tables", headers=headers)).status_code == 200
    denied = await client.post("/api/tables", headers=headers, json={
        "number": 9, "capacity": 4, "x": 0, "y": 0,
    })
    assert denied.status_code == 403
