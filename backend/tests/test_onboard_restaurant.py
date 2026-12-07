from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker


def test_onboarding_creates_owner_and_rolls_back_duplicate(db_session, monkeypatch):
    import onboard_restaurant
    from db_models import RestaurantDB, StaffAccountDB

    monkeypatch.setattr(
        onboard_restaurant,
        "SessionLocal",
        sessionmaker(bind=db_session.connection(), join_transaction_mode="create_savepoint"),
    )
    location = ("1 Example Road, London, United Kingdom", "Europe/London")
    restaurant_id, token = onboard_restaurant.create_restaurant_owner(
        "Example Restaurant", "Owner@example.test", location=location,
    )

    owner = db_session.scalar(select(StaffAccountDB).where(
        StaffAccountDB.email == "owner@example.test",
    ))
    assert owner is not None
    assert (owner.restaurant_id, owner.role) == (restaurant_id, "owner")
    restaurant = db_session.get(RestaurantDB, restaurant_id)
    assert restaurant.name == "Example Restaurant"
    assert (restaurant.address, restaurant.time_zone) == location

    assert owner.password_hash is None
    assert owner.invitation_hash == onboard_restaurant.token_digest(token)

    with pytest.raises(IntegrityError):
        onboard_restaurant.create_restaurant_owner(
            "Duplicate Restaurant", "owner@example.test", location=location,
        )
    assert db_session.scalar(select(RestaurantDB).where(
        RestaurantDB.name == "Duplicate Restaurant",
    )) is None


def test_address_lookup_filters_incomplete_matches(monkeypatch):
    import httpx

    from services.geocoding import resolve_addresses

    monkeypatch.setenv("GEOAPIFY_API_KEY", "test-key")
    address = "1 Example Road, London, United Kingdom"
    match = {
        "formatted": address, "street": "Example Road", "housenumber": "1",
        "country": "United Kingdom", "timezone": {"name": "Europe/London"},
    }

    def lookup(url, *, params, timeout):
        assert params["text"] == address
        assert params["type"] == "building"
        return httpx.Response(200, request=httpx.Request("GET", url), json={
            "results": [dict(match, housenumber=None), dict(match, timezone={"name": "Invalid/Zone"}), match, match],
        })

    monkeypatch.setattr(httpx, "get", lookup)
    assert resolve_addresses(address) == [(address, "Europe/London")]
    monkeypatch.delenv("GEOAPIFY_API_KEY")
    with pytest.raises(ValueError, match="GEOAPIFY_API_KEY"):
        resolve_addresses(address)


@pytest.mark.anyio
async def test_owner_invitation_lifecycle(client, db_session, monkeypatch):
    from main import app
    import onboard_restaurant
    from db_models import StaffAccountDB
    from routers.auth import current_account

    monkeypatch.delitem(app.dependency_overrides, current_account)
    monkeypatch.setattr(onboard_restaurant, "SessionLocal", sessionmaker(
        bind=db_session.connection(), join_transaction_mode="create_savepoint",
    ))
    email = "invited@example.test"
    password = "test-only-owner-password"
    restaurant_id, old_token = onboard_restaurant.create_restaurant_owner(
        "Invited restaurant", email, location=("Example address", "Europe/London"),
    )
    credentials = {"email": email, "password": password}
    path = "/api/auth/owner-activation"
    origin = {"Origin": "http://127.0.0.1:5173"}
    assert (await client.post("/api/auth/login", json=credentials)).status_code == 401
    assert (await client.get(path, headers=origin)).status_code == 405

    token = onboard_restaurant.reissue_invitation(email)
    assert (await client.post(path, headers=origin, json={"token": old_token, "password": password})).status_code == 400
    owner = db_session.scalar(select(StaffAccountDB).where(StaffAccountDB.email == email))
    owner.invitation_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.commit()
    assert (await client.post(path, headers=origin, json={"token": token, "password": password})).status_code == 400

    token = onboard_restaurant.reissue_invitation(email)
    db_session.expire_all()
    activation = {"token": token, "password": password}
    assert (await client.post(path, json=activation)).status_code == 403
    assert (await client.post(path, headers=origin, json={**activation, "password": "short"})).status_code == 422
    assert (await client.post(path, headers=origin, json=activation)).status_code == 204
    assert (await client.post(path, headers=origin, json=activation)).status_code == 400
    with pytest.raises(ValueError):
        onboard_restaurant.reissue_invitation(email)
    assert (await client.post("/api/auth/browser-login", headers=origin, json=credentials)).status_code == 204
    profile = (await client.get("/api/auth/me")).json()
    assert profile["restaurant_id"] == restaurant_id
    assert profile["password_change_required"] is False
