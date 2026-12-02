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
