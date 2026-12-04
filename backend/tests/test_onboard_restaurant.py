from hashlib import scrypt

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
    password = "test-only-owner-password"
    location = ("1 Example Road, London, United Kingdom", "Europe/London")
    restaurant_id = onboard_restaurant.create_restaurant_owner(
        "Example Restaurant", "Owner@example.test", password, location=location,
    )

    owner = db_session.scalar(select(StaffAccountDB).where(
        StaffAccountDB.email == "owner@example.test",
    ))
    assert owner is not None
    assert (owner.restaurant_id, owner.role) == (restaurant_id, "owner")
    restaurant = db_session.get(RestaurantDB, restaurant_id)
    assert restaurant.name == "Example Restaurant"
    assert (restaurant.address, restaurant.time_zone) == location

    algorithm, n, r, p, salt, digest = owner.password_hash.split("$")
    assert algorithm == "scrypt"
    assert scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p),
        maxmem=256 * 1024 * 1024,
    ).hex() == digest

    with pytest.raises(IntegrityError):
        onboard_restaurant.create_restaurant_owner(
            "Duplicate Restaurant", "owner@example.test", password, location=location,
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
