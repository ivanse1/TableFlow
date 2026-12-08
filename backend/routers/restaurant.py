from typing import Annotated, Self

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from db_models import RestaurantDB
from routers.auth import CurrentAccount, DB

router = APIRouter(prefix="/api/restaurant", tags=["Restaurant"])

ClockTime = Annotated[str, Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")]


class OpenPeriod(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opens_at: ClockTime
    closes_at: ClockTime
    last_seating_at: ClockTime | None = None

    @model_validator(mode="after")
    def check_period(self) -> Self:
        if self.opens_at == self.closes_at:
            raise ValueError("Opening and closing times must differ.")
        if self.last_seating_at is not None:
            inside = self.opens_at <= self.last_seating_at < self.closes_at
            if self.closes_at < self.opens_at:
                inside = self.last_seating_at >= self.opens_at or self.last_seating_at < self.closes_at
            if not inside:
                raise ValueError("Last seating must be within opening hours.")
        return self


Week = Annotated[list[OpenPeriod | None], Field(min_length=7, max_length=7)]


class OpeningHoursUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    days: Week
    default_booking_minutes: Annotated[int, Field(strict=True, ge=1, le=1439)] | None = None


class OnlinePartySize(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_online_party_size: Annotated[int, Field(strict=True, ge=1, le=2147483647)] | None


class OpeningHoursResponse(BaseModel):
    days: Week | None
    default_booking_minutes: int
    max_online_party_size: int | None


@router.get("/opening-hours")
def get_opening_hours(account: CurrentAccount, db: DB) -> OpeningHoursResponse:
    restaurant = db.get(RestaurantDB, account.restaurant_id)
    return OpeningHoursResponse(
        days=restaurant.opening_hours,
        default_booking_minutes=restaurant.default_booking_minutes,
        max_online_party_size=restaurant.max_online_party_size,
    )


@router.put("/opening-hours")
def save_opening_hours(data: OpeningHoursUpdate, account: CurrentAccount, db: DB) -> OpeningHoursResponse:
    if account.role not in {"owner", "manager"}:
        raise HTTPException(403, "Editing opening hours requires a manager or owner.")
    restaurant = db.get(RestaurantDB, account.restaurant_id)
    restaurant.opening_hours = data.model_dump()["days"]
    if data.default_booking_minutes is not None:
        restaurant.default_booking_minutes = data.default_booking_minutes
    db.commit()
    return OpeningHoursResponse(
        days=data.days,
        default_booking_minutes=restaurant.default_booking_minutes,
        max_online_party_size=restaurant.max_online_party_size,
    )


@router.patch("/online-party-size")
def save_online_party_size(data: OnlinePartySize, account: CurrentAccount, db: DB) -> OnlinePartySize:
    if account.role not in {"owner", "manager"}:
        raise HTTPException(403, "Editing the party size limit requires a manager or owner.")
    restaurant = db.get(RestaurantDB, account.restaurant_id)
    restaurant.max_online_party_size = data.max_online_party_size
    db.commit()
    return data
