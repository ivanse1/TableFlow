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
        restaurant_id=1, role="staff", password_change_required=False,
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
        "password_change_required": False, "time_zone": "Europe/Helsinki",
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
        restaurant_id=1, role="manager", password_change_required=False,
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


@pytest.mark.anyio
async def test_browser_session_requires_trusted_origin(client, db_session, monkeypatch):
    from main import app
    from routers.auth import current_account

    monkeypatch.delitem(app.dependency_overrides, current_account)
    password = "test-only-staff-password"
    account = StaffAccountDB(
        email="browser@example.test", password_hash=hash_password(password),
        restaurant_id=1, role="staff", password_change_required=False,
    )
    db_session.add(account)
    db_session.commit()
    data = {"email": account.email, "password": password}
    trusted = {"Origin": "http://127.0.0.1:5173"}
    foreign = {"Origin": "https://example.test"}

    rejected = await client.post("/api/auth/browser-login", json=data, headers=foreign)
    assert rejected.status_code == 403
    response = await client.post("/api/auth/browser-login", json=data, headers=trusted)
    assert response.status_code == 204
    assert response.content == b""
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "samesite=strict" in response.headers["set-cookie"].lower()
    assert response.headers["access-control-allow-credentials"] == "true"
    assert (await client.get("/api/tables", headers=trusted)).status_code == 200
    assert (await client.post("/api/auth/logout", headers=foreign)).status_code == 403
    assert (await client.post("/api/auth/logout", headers=trusted)).status_code == 204
    assert (await client.get("/api/auth/me", headers=trusted)).status_code == 401

@pytest.mark.anyio
async def test_temporary_password_blocks_work_and_change_revokes_sessions(client, db_session, monkeypatch):
    from main import app
    from routers.auth import current_account

    monkeypatch.delitem(app.dependency_overrides, current_account)
    password = "temporary-staff-password"
    account = StaffAccountDB(
        email="temporary@example.test", password_hash=hash_password(password),
        restaurant_id=1, role="staff",
    )
    db_session.add(account)
    db_session.commit()
    data = {"email": account.email, "password": password}
    origin = {"Origin": "http://127.0.0.1:5173"}

    bearer_login = await client.post("/api/auth/login", json=data)
    assert bearer_login.status_code == 200
    bearer = {"Authorization": f"Bearer {bearer_login.json()['access_token']}"}
    assert (await client.post("/api/auth/browser-login", json=data, headers=origin)).status_code == 204
    assert (await client.get("/api/auth/me")).json()["password_change_required"] is True
    assert (await client.get("/api/tables")).status_code == 403
    assert (await client.get("/api/reservations", headers=bearer)).status_code == 403

    change = {"current_password": password, "new_password": "updated-staff-password"}
    assert (await client.post("/api/auth/password", json=change)).status_code == 403
    wrong = {**change, "current_password": "incorrect"}
    assert (await client.post("/api/auth/password", json=wrong, headers=origin)).status_code == 400
    same = {**change, "new_password": password}
    assert (await client.post("/api/auth/password", json=same, headers=origin)).status_code == 400

    response = await client.post("/api/auth/password", json=change, headers=origin)
    assert response.status_code == 204
    assert "Max-Age=0" in response.headers["set-cookie"]
    assert (await client.get("/api/auth/me")).status_code == 401
    assert (await client.get("/api/auth/me", headers=bearer)).status_code == 401
    assert (await client.post("/api/auth/login", json=data)).status_code == 401
    data["password"] = change["new_password"]
    assert (await client.post("/api/auth/browser-login", json=data, headers=origin)).status_code == 204
    assert (await client.get("/api/auth/me")).json()["password_change_required"] is False
    assert (await client.get("/api/tables")).status_code == 200

@pytest.mark.anyio
async def test_restaurant_time_zone_is_validated_and_scoped(client, db_session, monkeypatch):
    from types import SimpleNamespace

    from db_models import RestaurantDB
    from main import app
    from routers.auth import current_account

    other = RestaurantDB(name="Other restaurant")
    db_session.add(other)
    db_session.commit()
    assert other.time_zone == "Europe/Helsinki"

    path = "/api/restaurant/time-zone"
    monkeypatch.setitem(app.dependency_overrides, current_account,
                        lambda: SimpleNamespace(restaurant_id=1, role="staff"))
    assert (await client.patch(path, json={"time_zone": "America/New_York"})).status_code == 403
    monkeypatch.setitem(app.dependency_overrides, current_account,
                        lambda: SimpleNamespace(restaurant_id=1, role="manager"))
    assert (await client.patch(path, json={"time_zone": "not/a-zone"})).status_code == 422
    assert (await client.patch(path, json={"time_zone": "UTC", "restaurant_id": other.id})).status_code == 422
    response = await client.patch(path, json={"time_zone": "America/New_York"})
    assert response.status_code == 200
    assert response.json() == {"time_zone": "America/New_York"}
    assert db_session.get(RestaurantDB, 1).time_zone == "America/New_York"
    assert db_session.get(RestaurantDB, other.id).time_zone == "Europe/Helsinki"
