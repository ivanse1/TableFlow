from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from db_models import RestaurantDB


def boundary(day: date, clock: time, zone: ZoneInfo, *, closing: bool = False) -> datetime:
    local = datetime.combine(day, clock)
    first = local.replace(tzinfo=zone).astimezone(UTC)
    second = local.replace(tzinfo=zone, fold=1).astimezone(UTC)
    if first.astimezone(zone).replace(tzinfo=None) != local:
        # A skipped wall time moves forward by the clock change.
        return max(first, second)
    return max(first, second) if closing else min(first, second)


def within_opening_hours(restaurant: RestaurantDB, starts_at: datetime, ends_at: datetime) -> bool:
    week = restaurant.opening_hours
    if week is None:
        return True

    zone = ZoneInfo(restaurant.time_zone)
    start = starts_at.astimezone(UTC)
    end = ends_at.astimezone(UTC)
    local_date = start.astimezone(zone).date()

    for day in (local_date - timedelta(days=1), local_date):
        period = week[day.weekday()]
        if period is None:
            continue
        opens = time.fromisoformat(period["opens_at"])
        closes = time.fromisoformat(period["closes_at"])
        closing_date = day + timedelta(days=1) if closes < opens else day
        opening = boundary(day, opens, zone)
        closing = boundary(closing_date, closes, zone, closing=True)
        if opening <= start < end <= closing:
            return True

    return False
