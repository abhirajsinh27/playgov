import calendar
from datetime import date, datetime, timezone
from typing import Dict, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.core.memberships import SPORTS_TIMEZONE, india_month_bounds_utc, utc_now
from app.models.attendance import Attendance
from app.models.holiday import FacilityHoliday
from app.models.registration import Registration
from app.models.sport import DEFAULT_OPERATING_DAYS
from app.schemas.attendance import (
    MonthlyAttendanceDay,
    MonthlyAttendanceResponse,
    MonthlyAttendanceSummary,
)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _iter_valid_months(start_date: date, end_date: date) -> List[str]:
    months: List[str] = []
    year, month = start_date.year, start_date.month
    while (year, month) <= (end_date.year, end_date.month):
        months.append(f"{year:04d}-{month:02d}")
        if month == 12:
            year += 1
            month = 1
        else:
            month += 1
    return months


def compute_monthly_attendance(
    db: Session,
    registration: Registration,
    month_str: Optional[str] = None,
    now_utc: Optional[datetime] = None,
) -> MonthlyAttendanceResponse:
    now = _as_utc(now_utc or utc_now())
    now_ist = now.astimezone(SPORTS_TIMEZONE)
    today_ist = now_ist.date()

    if month_str:
        year_part, month_part = month_str.split("-")
        year, month_num = int(year_part), int(month_part)
        if not 1 <= month_num <= 12:
            raise ValueError("Month must be between 01 and 12.")
    else:
        year, month_num = today_ist.year, today_ist.month
        month_str = f"{year:04d}-{month_num:02d}"

    first_day = date(year, month_num, 1)
    days_in_month = calendar.monthrange(year, month_num)[1]
    last_day = date(year, month_num, days_in_month)
    month_start_utc, next_month_start_utc = india_month_bounds_utc(first_day)

    sport = registration.sport
    facility = registration.facility
    operating_days = (
        list(sport.operating_days)
        if sport and sport.operating_days is not None
        else list(DEFAULT_OPERATING_DAYS)
    )

    is_paid_membership = (
        registration.payment_status == "paid"
        and registration.paid_at is not None
        and registration.membership_expires_at is not None
    )

    paid_date: Optional[date] = None
    expires_date: Optional[date] = None
    suspended_date: Optional[date] = None
    valid_months: List[str] = []
    is_expired = False

    if is_paid_membership:
        paid_date = _as_utc(registration.paid_at).astimezone(SPORTS_TIMEZONE).date()
        expires_date = _as_utc(registration.membership_expires_at).astimezone(SPORTS_TIMEZONE).date()
        if registration.status == "suspended" and registration.suspended_at is not None:
            suspended_date = _as_utc(registration.suspended_at).astimezone(SPORTS_TIMEZONE).date()
        valid_months = _iter_valid_months(paid_date, expires_date)
        is_expired = _as_utc(registration.membership_expires_at) <= now

    present_map: Dict[date, tuple[str, Optional[str]]] = {}
    holiday_map: Dict[date, str] = {}

    if is_paid_membership:
        attendance_records = (
            db.query(Attendance)
            .options(joinedload(Attendance.recorded_by_user))
            .filter(
                Attendance.user_id == registration.user_id,
                Attendance.facility_id == registration.facility_id,
                Attendance.sport_id == registration.sport_id,
                Attendance.type == "in",
                Attendance.timestamp >= month_start_utc,
                Attendance.timestamp < next_month_start_utc,
            )
            .order_by(Attendance.timestamp.asc())
            .all()
        )
        for rec in attendance_records:
            rec_ist = _as_utc(rec.timestamp).astimezone(SPORTS_TIMEZONE)
            rec_date = rec_ist.date()
            if rec_date not in present_map:
                present_map[rec_date] = (
                    rec_ist.strftime("%H:%M"),
                    rec.recorded_by_user.full_name
                    if rec.recorded_by_user
                    else None,
                )

        holidays = (
            db.query(FacilityHoliday)
            .filter(
                FacilityHoliday.date >= first_day,
                FacilityHoliday.date <= last_day,
                or_(
                    FacilityHoliday.facility_id.is_(None),
                    FacilityHoliday.facility_id == registration.facility_id,
                ),
            )
            .order_by(FacilityHoliday.facility_id.asc().nullsfirst())
            .all()
        )
        for holiday in holidays:
            holiday_map[holiday.date] = holiday.reason

    days: List[MonthlyAttendanceDay] = []
    present_count = 0
    absent_count = 0

    for day_num in range(1, days_in_month + 1):
        d = date(year, month_num, day_num)
        if (
            not is_paid_membership
            or d < paid_date
            or d > expires_date
            or (suspended_date is not None and d >= suspended_date)
        ):
            days.append(MonthlyAttendanceDay(date=d, status="not_member"))
            continue

        if d in present_map:
            present_count += 1
            entry_time, recorded_by_name = present_map[d]
            days.append(
                MonthlyAttendanceDay(
                    date=d,
                    status="present",
                    entry_time=entry_time,
                    recorded_by_name=recorded_by_name,
                )
            )
        elif d in holiday_map:
            days.append(
                MonthlyAttendanceDay(
                    date=d,
                    status="holiday",
                    holiday_reason=holiday_map[d],
                )
            )
        elif d.weekday() not in operating_days:
            days.append(MonthlyAttendanceDay(date=d, status="closed"))
        elif d > today_ist:
            days.append(MonthlyAttendanceDay(date=d, status="upcoming"))
        elif d < today_ist:
            absent_count += 1
            days.append(MonthlyAttendanceDay(date=d, status="absent"))
        else:
            # d == today_ist
            if sport and sport.end_time is not None and now_ist.time().replace(tzinfo=None) >= sport.end_time:
                absent_count += 1
                days.append(MonthlyAttendanceDay(date=d, status="absent"))
            else:
                days.append(MonthlyAttendanceDay(date=d, status="today"))

    scheduled_days = present_count + absent_count
    percentage = round((present_count / scheduled_days) * 100, 1) if scheduled_days > 0 else 0.0

    return MonthlyAttendanceResponse(
        registration_id=registration.id,
        month=month_str,
        facility_id=registration.facility_id,
        facility_name=facility.name if facility else "Sports Complex",
        sport_id=registration.sport_id,
        sport_name=sport.name if sport else "Sport",
        start_time=sport.start_time if sport else None,
        end_time=sport.end_time if sport else None,
        operating_days=operating_days,
        paid_at=registration.paid_at,
        membership_expires_at=registration.membership_expires_at,
        is_expired=is_expired,
        valid_months=valid_months,
        days=days,
        summary=MonthlyAttendanceSummary(
            scheduled_days=scheduled_days,
            present=present_count,
            absent=absent_count,
            percentage=percentage,
        ),
    )
