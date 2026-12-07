import pytest

from db_models import RestaurantDB, StaffAccountDB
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
    assert (await client.get(path)).json() == {"days": None}

    days = [None] * 6 + [{"opens_at": "18:00", "closes_at": "02:00"}]
    assert (await client.put(path, headers=origin, json={"days": days[:6]})).status_code == 422
    invalid_day = [None] * 6 + [{"opens_at": "18:00", "closes_at": "18:00"}]
    assert (await client.put(path, headers=origin, json={"days": invalid_day})).status_code == 422
    assert (await client.put(path, headers=origin, json={"days": days, "restaurant_id": other.id})).status_code == 422
    assert (await client.put(path, json={"days": days})).status_code == 403
    response = await client.put(path, headers=origin, json={"days": days})
    assert response.status_code == 200
    assert (await client.get(path)).json() == {"days": days}
    assert db_session.get(RestaurantDB, other.id).opening_hours is None

    account.role = "staff"
    db_session.commit()
    assert (await client.get(path)).json() == {"days": days}
    assert (await client.put(path, headers=origin, json={"days": [None] * 7})).status_code == 403
