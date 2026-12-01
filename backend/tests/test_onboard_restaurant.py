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
    restaurant_id = onboard_restaurant.create_restaurant_owner(
        "Example Restaurant", "Owner@example.test", password,
    )

    owner = db_session.scalar(select(StaffAccountDB).where(
        StaffAccountDB.email == "owner@example.test",
    ))
    assert owner is not None
    assert (owner.restaurant_id, owner.role) == (restaurant_id, "owner")
    assert db_session.get(RestaurantDB, restaurant_id).name == "Example Restaurant"

    algorithm, n, r, p, salt, digest = owner.password_hash.split("$")
    assert algorithm == "scrypt"
    assert scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p),
        maxmem=256 * 1024 * 1024,
    ).hex() == digest

    with pytest.raises(IntegrityError):
        onboard_restaurant.create_restaurant_owner(
            "Duplicate Restaurant", "owner@example.test", password,
        )
    assert db_session.scalar(select(RestaurantDB).where(
        RestaurantDB.name == "Duplicate Restaurant",
    )) is None
