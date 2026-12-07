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

    @model_validator(mode="after")
    def check_distinct_times(self) -> Self:
        if self.opens_at == self.closes_at:
            raise ValueError("Opening and closing times must differ.")
        return self


Week = Annotated[list[OpenPeriod | None], Field(min_length=7, max_length=7)]


class OpeningHoursUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    days: Week


class OpeningHoursResponse(BaseModel):
    days: Week | None


@router.get("/opening-hours")
def get_opening_hours(account: CurrentAccount, db: DB) -> OpeningHoursResponse:
    restaurant = db.get(RestaurantDB, account.restaurant_id)
    return OpeningHoursResponse(days=restaurant.opening_hours)


@router.put("/opening-hours")
def save_opening_hours(data: OpeningHoursUpdate, account: CurrentAccount, db: DB) -> OpeningHoursResponse:
    if account.role not in {"owner", "manager"}:
        raise HTTPException(403, "Editing opening hours requires a manager or owner.")
    restaurant = db.get(RestaurantDB, account.restaurant_id)
    restaurant.opening_hours = data.model_dump()["days"]
    db.commit()
    return OpeningHoursResponse(days=data.days)
