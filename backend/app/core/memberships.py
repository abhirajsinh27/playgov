import calendar
from datetime import date, datetime, time, timezone
from typing import Optional
from zoneinfo import ZoneInfo


SPORTS_TIMEZONE = ZoneInfo("Asia/Kolkata")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def india_month(value: Optional[datetime] = None) -> date:
    current = value or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    local = current.astimezone(SPORTS_TIMEZONE)
    return date(local.year, local.month, 1)


def india_month_bounds_utc(month: date) -> tuple[datetime, datetime]:
    next_year = month.year + (1 if month.month == 12 else 0)
    next_month = date(next_year, month.month % 12 + 1, 1)
    start_local = datetime.combine(month, time.min, tzinfo=SPORTS_TIMEZONE)
    end_local = datetime.combine(next_month, time.min, tzinfo=SPORTS_TIMEZONE)
    return (
        start_local.astimezone(timezone.utc),
        end_local.astimezone(timezone.utc)
    )


def add_calendar_month(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    local = value.astimezone(SPORTS_TIMEZONE)
    month_index = local.month % 12 + 1
    year = local.year + (1 if local.month == 12 else 0)
    day = min(local.day, calendar.monthrange(year, month_index)[1])
    expires_local = local.replace(year=year, month=month_index, day=day)
    return expires_local.astimezone(timezone.utc)
