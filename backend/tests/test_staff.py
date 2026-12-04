import pytest

from db_models import StaffAccountDB
from onboard_restaurant import hash_password


@pytest.mark.anyio
async def test_staff_creation_requires_role_and_uses_session_restaurant(client, db_session, monkeypatch):
    from main import app
    from routers.auth import current_account

    monkeypatch.delitem(app.dependency_overrides, current_account)
    password = "temporary-staff-password"
    owner = StaffAccountDB(
        email="owner@example.com", role="owner", restaurant_id=1,
        password_hash=hash_password(password), password_change_required=False,
    )
    db_session.add(owner)
    db_session.commit()
    data = {"email": "Manager@example.com", "role": "manager", "temporary_password": password}
    assert (await client.post("/api/staff", json=data)).status_code == 401

    origin = {"Origin": "http://127.0.0.1:5173"}
    login = {"email": owner.email, "password": password}
    assert (await client.post("/api/auth/browser-login", json=login, headers=origin)).status_code == 204
    assert (await client.post("/api/staff", json=data)).status_code == 403
    assert (await client.post("/api/staff", json={**data, "restaurant_id": 2}, headers=origin)).status_code == 422
    response = await client.post("/api/staff", json=data, headers=origin)
    assert response.status_code == 201
    created = response.json()
    assert created == {
        "id": created["id"], "email": "manager@example.com", "role": "manager",
        "restaurant_id": 1, "password_change_required": True,
    }
    assert (await client.post("/api/staff", json=data, headers=origin)).status_code == 409

    owner.role = "manager"
    db_session.commit()
    data["email"] = "employee@example.com"
    assert (await client.post("/api/staff", json=data, headers=origin)).status_code == 403
    data["role"] = "staff"
    assert (await client.post("/api/staff", json=data, headers=origin)).status_code == 201

    employee_login = {"email": data["email"], "password": password}
    assert (await client.post("/api/auth/browser-login", json=employee_login, headers=origin)).status_code == 204
    data["email"] = "another@example.com"
    assert (await client.post("/api/staff", json=data, headers=origin)).status_code == 403

    owner.role = "staff"
    db_session.commit()
    assert (await client.post("/api/auth/browser-login", json=login, headers=origin)).status_code == 204
    assert (await client.post("/api/staff", json=data, headers=origin)).status_code == 403

@pytest.mark.anyio
async def test_shared_tablet_session_is_independent_of_personal_session(client, db_session, monkeypatch):
    from httpx import ASGITransport, AsyncClient

    from db_models import RestaurantTableDB
    from main import app
    from routers.auth import current_account

    monkeypatch.delitem(app.dependency_overrides, current_account)
    password = "test-only-staff-password"
    password_hash = hash_password(password)
    tablet_account = StaffAccountDB(
        email="tablet@example.com", role="staff", restaurant_id=1,
        password_hash=password_hash, password_change_required=False,
    )
    personal_account = StaffAccountDB(
        email="server@example.com", role="staff", restaurant_id=1,
        password_hash=password_hash, password_change_required=False,
    )
    table = RestaurantTableDB(restaurant_id=1, number=42, capacity=4, x=0, y=0)
    db_session.add_all([tablet_account, personal_account, table])
    db_session.commit()
    origin = {"Origin": "http://127.0.0.1:5173"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url=client.base_url) as tablet:
        for browser, account in ((tablet, tablet_account), (client, personal_account)):
            login = await browser.post("/api/auth/browser-login", headers=origin, json={
                "email": account.email, "password": password,
            })
            assert login.status_code == 204

        booking = await tablet.post("/api/reservations", headers=origin, json={
            "guest_name": "Shared tablet guest", "guest_count": 2, "table_ids": [table.id],
            "starts_at": "2099-01-01T10:00:00Z", "ends_at": "2099-01-01T11:00:00Z",
        })
        assert booking.status_code == 201
        reservations = await client.get("/api/reservations")
        assert any(item["id"] == booking.json()["id"] for item in reservations.json())
        assert (await tablet.patch(f"/api/tables/{table.id}", headers=origin, json={"capacity": 6})).status_code == 403
        assert (await tablet.post("/api/staff", headers=origin, json={
            "email": "new@example.com", "role": "staff", "temporary_password": password,
        })).status_code == 403

        assert (await tablet.post("/api/auth/logout", headers=origin)).status_code == 204
        assert (await tablet.get("/api/reservations")).status_code == 401
        assert (await client.get("/api/auth/me")).json()["email"] == personal_account.email
