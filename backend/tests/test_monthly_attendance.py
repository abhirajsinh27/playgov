import uuid
from datetime import date, datetime, time, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.v1.attendance import get_my_monthly_attendance
from app.api.v1.facilities import create_holiday, delete_holiday
from app.core.attendance_calendar import compute_monthly_attendance
from app.core.db import Base
from app.models.attendance import Attendance
from app.models.facility import Facility
from app.models.holiday import FacilityHoliday
from app.models.registration import Registration
from app.models.sport import Sport
from app.models.user import User
from app.schemas.holiday import HolidayCreate


def _make_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine)()


def _seed_basic(db, operating_days=None):
    facility = Facility(name="Vastral Complex", address="Ahmedabad")
    other_facility = Facility(name="Bapunagar Complex", address="Ahmedabad")
    db.add_all([facility, other_facility])
    db.flush()

    sport = Sport(
        facility_id=facility.id,
        name="Swimming",
        monthly_price=600,
        start_time=time(6, 0),
        end_time=time(9, 0),
        operating_days=operating_days if operating_days is not None else [0, 1, 2, 3, 4, 5],
    )
    sport_two = Sport(
        facility_id=facility.id,
        name="Badminton",
        monthly_price=500,
        start_time=time(17, 0),
        end_time=time(20, 0),
        operating_days=[0, 2, 4],  # Mon, Wed, Fri
    )
    citizen = User(email="citizen@example.com", hashed_password="h", role="citizen")
    other_citizen = User(email="other@example.com", hashed_password="h", role="citizen")
    manager = User(
        email="mgr@example.com",
        hashed_password="h",
        role="complex_manager",
        facility_id=facility.id,
    )
    super_admin = User(email="sa@example.com", hashed_password="h", role="super_admin")
    db.add_all([sport, sport_two, citizen, other_citizen, manager, super_admin])
    db.commit()
    return facility, other_facility, sport, sport_two, citizen, other_citizen, manager, super_admin


def test_mid_month_join_and_expiry_with_holidays_and_closed_days():
    db = _make_db()
    facility, other_facility, sport, _, citizen, _, _, _ = _seed_basic(db)

    # Joined 2026-03-10 10:00 IST (04:30 UTC), expires 2026-04-10 10:00 IST
    reg = Registration(
        user_id=citizen.id,
        facility_id=facility.id,
        sport_id=sport.id,
        status="approved",
        payment_status="paid",
        paid_at=datetime(2026, 3, 10, 4, 30, tzinfo=timezone.utc),
        membership_expires_at=datetime(2026, 4, 10, 4, 30, tzinfo=timezone.utc),
    )
    db.add(reg)
    db.flush()

    # Global holiday on 2026-03-14 (Sat), facility holiday on 2026-03-16 (Mon)
    # Other facility holiday on 2026-03-17 (Tue) must NOT affect Vastral
    db.add_all([
        FacilityHoliday(date=date(2026, 3, 14), reason="Holi", facility_id=None),
        FacilityHoliday(date=date(2026, 3, 16), reason="Pool Maintenance", facility_id=facility.id),
        FacilityHoliday(date=date(2026, 3, 17), reason="Other Complex Event", facility_id=other_facility.id),
    ])

    # Present on 2026-03-10 at 06:30 IST (01:00 UTC) and 2026-03-11 at 06:45 IST
    db.add_all([
        Attendance(
            user_id=citizen.id,
            facility_id=facility.id,
            sport_id=sport.id,
            type="in",
            timestamp=datetime(2026, 3, 10, 1, 0, tzinfo=timezone.utc),
        ),
        Attendance(
            user_id=citizen.id,
            facility_id=facility.id,
            sport_id=sport.id,
            type="in",
            timestamp=datetime(2026, 3, 11, 1, 15, tzinfo=timezone.utc),
        ),
    ])
    db.commit()
    db.refresh(reg)

    # Evaluate on 2026-03-18 07:00 IST (01:30 UTC) - during slot!
    now_during_slot = datetime(2026, 3, 18, 1, 30, tzinfo=timezone.utc)
    march = compute_monthly_attendance(db, reg, "2026-03", now_utc=now_during_slot)

    by_day = {d.date: d for d in march.days}
    assert march.valid_months == ["2026-03", "2026-04"]
    assert by_day[date(2026, 3, 9)].status == "not_member"
    assert by_day[date(2026, 3, 10)].status == "present"
    assert by_day[date(2026, 3, 10)].entry_time == "06:30"
    assert by_day[date(2026, 3, 11)].status == "present"
    assert by_day[date(2026, 3, 12)].status == "absent"
    assert by_day[date(2026, 3, 14)].status == "holiday"
    assert by_day[date(2026, 3, 14)].holiday_reason == "Holi"
    assert by_day[date(2026, 3, 15)].status == "closed"  # Sunday
    assert by_day[date(2026, 3, 16)].status == "holiday"
    assert by_day[date(2026, 3, 17)].status == "absent"  # Other facility holiday ignored
    assert by_day[date(2026, 3, 18)].status == "today"  # Before 09:00 IST slot end
    assert by_day[date(2026, 3, 19)].status == "upcoming"

    # Evaluate on 2026-03-18 09:30 IST (04:00 UTC) - after slot ends!
    now_after_slot = datetime(2026, 3, 18, 4, 0, tzinfo=timezone.utc)
    march_after = compute_monthly_attendance(db, reg, "2026-03", now_utc=now_after_slot)
    by_day_after = {d.date: d for d in march_after.days}
    assert by_day_after[date(2026, 3, 18)].status == "absent"

    # Check April expiry mid-month (evaluated in May)
    april = compute_monthly_attendance(
        db, reg, "2026-04", now_utc=datetime(2026, 5, 1, 0, 0, tzinfo=timezone.utc)
    )
    april_days = {d.date: d for d in april.days}
    assert april.is_expired is True
    assert april_days[date(2026, 4, 10)].status == "absent"
    assert april_days[date(2026, 4, 11)].status == "not_member"


def test_midnight_ist_edge_and_month_boundary():
    db = _make_db()
    facility, _, sport, _, citizen, _, _, _ = _seed_basic(db)

    # 2026-03-31 20:00 UTC == 2026-04-01 01:30 IST!
    reg = Registration(
        user_id=citizen.id,
        facility_id=facility.id,
        sport_id=sport.id,
        status="approved",
        payment_status="paid",
        paid_at=datetime(2026, 3, 31, 20, 0, tzinfo=timezone.utc),
        membership_expires_at=datetime(2026, 4, 30, 18, 0, tzinfo=timezone.utc),
    )
    db.add(reg)
    db.flush()

    # Check-in at 2026-04-01 01:00 UTC == 2026-04-01 06:30 IST
    db.add(
        Attendance(
            user_id=citizen.id,
            facility_id=facility.id,
            sport_id=sport.id,
            type="in",
            timestamp=datetime(2026, 4, 1, 1, 0, tzinfo=timezone.utc),
        )
    )
    db.commit()
    db.refresh(reg)

    march = compute_monthly_attendance(
        db, reg, "2026-03", now_utc=datetime(2026, 4, 2, 10, 0, tzinfo=timezone.utc)
    )
    assert all(d.status == "not_member" for d in march.days)
    assert march.valid_months == ["2026-04"]

    april = compute_monthly_attendance(
        db, reg, "2026-04", now_utc=datetime(2026, 4, 2, 10, 0, tzinfo=timezone.utc)
    )
    assert april.days[0].date == date(2026, 4, 1)
    assert april.days[0].status == "present"
    assert april.days[0].entry_time == "06:30"


def test_multiple_sports_and_no_membership():
    db = _make_db()
    facility, _, sport_one, sport_two, citizen, _, _, _ = _seed_basic(db)

    unpaid_reg = Registration(
        user_id=citizen.id,
        facility_id=facility.id,
        sport_id=sport_one.id,
        status="pending",
        payment_status="unpaid",
    )
    paid_two = Registration(
        user_id=citizen.id,
        facility_id=facility.id,
        sport_id=sport_two.id,
        status="approved",
        payment_status="paid",
        paid_at=datetime(2026, 3, 1, 0, 0, tzinfo=timezone.utc),
        membership_expires_at=datetime(2026, 3, 31, 18, 0, tzinfo=timezone.utc),
    )
    db.add_all([unpaid_reg, paid_two])
    db.commit()
    db.refresh(unpaid_reg)
    db.refresh(paid_two)

    no_member_res = compute_monthly_attendance(
        db, unpaid_reg, "2026-03", now_utc=datetime(2026, 3, 15, 10, 0, tzinfo=timezone.utc)
    )
    assert no_member_res.summary.scheduled_days == 0
    assert all(d.status == "not_member" for d in no_member_res.days)

    badminton_res = compute_monthly_attendance(
        db, paid_two, "2026-03", now_utc=datetime(2026, 3, 4, 10, 0, tzinfo=timezone.utc)
    )
    # Badminton operates Mon(0), Wed(2), Fri(4). 2026-03-01 is Sun(6)->closed, 02 Mon->absent, 03 Tue->closed
    by_day = {d.date: d for d in badminton_res.days}
    assert by_day[date(2026, 3, 1)].status == "closed"
    assert by_day[date(2026, 3, 2)].status == "absent"
    assert by_day[date(2026, 3, 3)].status == "closed"


def test_citizen_cannot_read_another_citizens_monthly_attendance():
    db = _make_db()
    facility, _, sport, _, citizen, other_citizen, _, _ = _seed_basic(db)

    reg = Registration(
        user_id=citizen.id,
        facility_id=facility.id,
        sport_id=sport.id,
        status="approved",
        payment_status="paid",
        paid_at=datetime(2026, 3, 1, 0, 0, tzinfo=timezone.utc),
        membership_expires_at=datetime(2026, 4, 1, 0, 0, tzinfo=timezone.utc),
    )
    db.add(reg)
    db.commit()

    with pytest.raises(HTTPException) as exc:
        get_my_monthly_attendance(
            registration_id=reg.id,
            month="2026-03",
            db=db,
            current_user=other_citizen,
        )
    assert exc.value.status_code == 404


def test_holiday_permissions_for_manager_and_super_admin():
    db = _make_db()
    facility, other_facility, _, _, _, _, manager, super_admin = _seed_basic(db)

    # Manager creates holiday for own complex
    h_own = create_holiday(
        HolidayCreate(date=date(2026, 5, 1), reason="Gujarat Day", facility_id=facility.id),
        db=db,
        current_user=manager,
    )
    assert h_own.facility_id == facility.id

    # Manager cannot create holiday for another complex
    with pytest.raises(HTTPException) as exc_other:
        create_holiday(
            HolidayCreate(date=date(2026, 5, 2), reason="Test", facility_id=other_facility.id),
            db=db,
            current_user=manager,
        )
    assert exc_other.value.status_code == 403

    # Super admin creates global holiday; manager cannot delete it
    h_global = create_holiday(
        HolidayCreate(date=date(2026, 8, 15), reason="Independence Day", facility_id=None),
        db=db,
        current_user=super_admin,
    )
    assert h_global.facility_id is None

    with pytest.raises(HTTPException) as exc_del:
        delete_holiday(h_global.id, db=db, current_user=manager)
    assert exc_del.value.status_code == 403
