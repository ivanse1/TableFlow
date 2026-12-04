from zoneinfo import available_timezones

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from db_models import RestaurantDB
from routers.auth import CurrentAccount, DB

router = APIRouter(prefix="/api/restaurant", tags=["Restaurant"])
TIME_ZONES = available_timezones()


class RestaurantTimeZone(BaseModel):
    model_config = ConfigDict(extra="forbid")

    time_zone: str = Field(min_length=1, max_length=100)


@router.patch("/time-zone")
def update_time_zone(data: RestaurantTimeZone, account: CurrentAccount, db: DB) -> RestaurantTimeZone:
    if account.role not in {"owner", "manager"}:
        raise HTTPException(403, "Restaurant settings require a manager or owner.")
    if data.time_zone not in TIME_ZONES:
        raise HTTPException(422, "Enter a valid IANA time zone, such as Europe/Helsinki.")

    restaurant = db.get(RestaurantDB, account.restaurant_id)
    restaurant.time_zone = data.time_zone
    db.commit()
    return data
