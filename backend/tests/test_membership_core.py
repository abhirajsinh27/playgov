import asyncio
import uuid
from datetime import date, datetime, time, timedelta, timezone

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import sessionmaker

import app.api.v1.registrations as registrations_api
from app.api.v1.attendance import _create_checkin_record
from app.api.v1.auth import update_me
from app.api.v1.facilities import list_facilities
from app.api.v1.registrations import (
    approve_registration,
    get_registration_receipt,
    list_my_notices,
    reapply_registration,
    reject_registration,
    renew_registration,
    suspend_registration,
)
from app.core.db import Base
from app.core.attendance_calendar import compute_monthly_attendance
from app.core.memberships import SPORTS_TIMEZONE, utc_now
from app.models.facility import Facility
from app.models.registration import Registration
from app.models.sport import Sport
from app.models.user import User
from app.schemas.attendance import AttendanceCreate
from app.schemas.auth import UserProfileUpdate
from app.schemas.registration import RejectRegistrationRequest, SuspendRegistrationRequest


def _make_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine)()


def test_profile_update_validates_indian_phone():
    with pytest.raises(ValidationError):
        UserProfileUpdate(phone="12345")

    db = _make_db()
    user = User(email="c@example.com", hashed_password="h", role="citizen")
    db.add(user)
    db.commit()
    db.refresh(user)

    updated = update_me(
        UserProfileUpdate(
            full_name="Aarav Patel",
            phone="+91 98765-43210",
            date_of_birth=date(1998, 5, 10),
            address="Vastral, Ahmedabad",
            emergency_contact_name="Riya Patel",
            emergency_contact_phone="09876543211",
        ),
        db=db,
        current_user=user,
    )
    assert updated.phone == "9876543210"
    assert updated.emergency_contact_phone == "9876543211"


def test_two_approvals_for_last_seat_allow_exactly_one(monkeypatch):
    db = _make_db()
    fac = Facility(name="Vastral", address="Ahmedabad")
    db.add(fac)
    db.flush()
    sport = Sport(
        facility_id=fac.id,
        name="Swimming",
        monthly_price=600,
        start_time=time(6, 0),
        end_time=time(9, 0),
        capacity=1,
    )
    u1 = User(email="u1@example.com", hashed_password="h", role="citizen")
    u2 = User(email="u2@example.com", hashed_password="h", role="citizen")
    mgr = User(email="mgr@example.com", hashed_password="h", role="complex_manager", facility_id=fac.id)
    db.add_all([sport, u1, u2, mgr])
    db.flush()

    r1 = Registration(user_id=u1.id, facility_id=fac.id, sport_id=sport.id, status="pending", payment_status="unpaid")
    r2 = Registration(user_id=u2.id, facility_id=fac.id, sport_id=sport.id, status="pending", payment_status="unpaid")
    db.add_all([r1, r2])
    db.commit()

    lock_order = []
    lock_sport = registrations_api._lock_sport_for_capacity
    count_occupied = registrations_api._sport_occupied_seats

    def tracked_lock(session, sport_id):
        lock_order.append("lock")
        return lock_sport(session, sport_id)

    def tracked_count(session, sport_id):
        lock_order.append("count")
        return count_occupied(session, sport_id)

    monkeypatch.setattr(registrations_api, "_lock_sport_for_capacity", tracked_lock)
    monkeypatch.setattr(registrations_api, "_sport_occupied_seats", tracked_count)

    approve_registration(r1.id, db=db, admin=mgr)
    facilities = list_facilities(db=db, current_user=u2)
    assert facilities[0].sports[0].seats_left == 0

    with pytest.raises(HTTPException) as exc:
        approve_registration(r2.id, db=db, admin=mgr)
    assert exc.value.status_code == 409
    assert [r.status for r in db.query(Registration).order_by(Registration.id).all()].count("approved") == 1
    assert lock_order == ["lock", "count", "lock", "count"]


def test_capacity_lock_query_emits_for_update():
    db = _make_db()
    facility = Facility(name="Vastral", address="Ahmedabad")
    db.add(facility)
    db.flush()
    sport = Sport(facility_id=facility.id, name="Swimming", capacity=1)
    db.add(sport)
    db.flush()

    query = db.query(Sport).filter(Sport.id == sport.id).with_for_update()
    statement = str(query.statement.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE" in statement


def test_reject_with_reason_and_reapply():
    with pytest.raises(ValidationError):
        RejectRegistrationRequest(reason="   ")

    db = _make_db()
    fac = Facility(name="Vastral", address="Ahmedabad")
    db.add(fac)
    db.flush()
    sport = Sport(facility_id=fac.id, name="Badminton", monthly_price=500, start_time=time(6, 0), end_time=time(9, 0))
    citizen = User(email="c@example.com", hashed_password="h", role="citizen")
    mgr = User(email="mgr@example.com", hashed_password="h", role="complex_manager", facility_id=fac.id)
    db.add_all([sport, citizen, mgr])
    db.flush()

    reg = Registration(
        user_id=citizen.id,
        facility_id=fac.id,
        sport_id=sport.id,
        doctor_letter_path="letters/test.pdf",
        status="pending",
    )
    db.add(reg)
    db.commit()

    rejected = reject_registration(
        reg.id,
        RejectRegistrationRequest(reason="Doctor stamp is missing"),
        db=db,
        admin=mgr,
    )
    assert rejected.status == "rejected"
    assert rejected.rejection_reason == "Doctor stamp is missing"

    notices = list_my_notices(db=db, current_user=citizen)
    assert any(n.type == "rejected" and "Doctor stamp is missing" in n.message for n in notices)

    reapplied = asyncio.run(reapply_registration(reg.id, doctor_letter=None, db=db, current_user=citizen))
    assert reapplied.status == "pending"
    assert reapplied.rejection_reason is None


def test_suspended_membership_blocks_reapplication_for_same_sport():
    db = _make_db()
    facility = Facility(name="Vastral", address="Ahmedabad")
    db.add(facility)
    db.flush()
    sport = Sport(facility_id=facility.id, name="Badminton")
    citizen = User(email="c@example.com", hashed_password="h", role="citizen")
    db.add_all([sport, citizen])
    db.flush()
    rejected = Registration(
        user_id=citizen.id,
        facility_id=facility.id,
        sport_id=sport.id,
        doctor_letter_path="letters/rejected.pdf",
        status="rejected",
    )
    suspended = Registration(
        user_id=citizen.id,
        facility_id=facility.id,
        sport_id=sport.id,
        status="suspended",
        suspension_reason="Safety violation",
    )
    db.add_all([rejected, suspended])
    db.commit()

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            reapply_registration(
                rejected.id,
                doctor_letter=None,
                db=db,
                current_user=citizen,
            )
        )

    assert exc.value.status_code == 403
    assert "Safety violation" in exc.value.detail
    db.refresh(rejected)
    assert rejected.status == "rejected"


def test_suspended_membership_blocks_renewal_for_same_sport():
    db = _make_db()
    facility = Facility(name="Vastral", address="Ahmedabad")
    db.add(facility)
    db.flush()
    sport = Sport(facility_id=facility.id, name="Swimming")
    citizen = User(email="c@example.com", hashed_password="h", role="citizen")
    db.add_all([sport, citizen])
    db.flush()
    now = datetime.now(timezone.utc)
    expired = Registration(
        user_id=citizen.id,
        facility_id=facility.id,
        sport_id=sport.id,
        doctor_letter_path="letters/expired.pdf",
        status="approved",
        payment_status="paid",
        paid_at=now - timedelta(days=10),
        membership_expires_at=now - timedelta(days=1),
    )
    suspended = Registration(
        user_id=citizen.id,
        facility_id=facility.id,
        sport_id=sport.id,
        status="suspended",
        suspension_reason="Safety violation",
    )
    db.add_all([expired, suspended])
    db.commit()

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            renew_registration(
                expired.id,
                doctor_letter=None,
                db=db,
                current_user=citizen,
            )
        )

    assert exc.value.status_code == 403
    assert "Safety violation" in exc.value.detail


def test_receipt_renewal_and_suspension():
    db = _make_db()
    fac = Facility(name="Vastral", address="Ahmedabad")
    other_fac = Facility(name="Bapunagar", address="Ahmedabad")
    db.add_all([fac, other_fac])
    db.flush()
    sport = Sport(facility_id=fac.id, name="Swimming", monthly_price=600, start_time=time(6, 0), end_time=time(23, 0))
    citizen = User(email="c@example.com", full_name="Citizen One", hashed_password="h", role="citizen")
    mgr = User(email="mgr@example.com", hashed_password="h", role="complex_manager", facility_id=fac.id)
    other_mgr = User(email="other@example.com", hashed_password="h", role="complex_manager", facility_id=other_fac.id)
    db.add_all([sport, citizen, mgr, other_mgr])
    db.flush()

    now = datetime.now(timezone.utc)
    recent_paid = Registration(
        user_id=citizen.id,
        facility_id=fac.id,
        sport_id=sport.id,
        doctor_letter_path="letters/recent.pdf",
        status="approved",
        payment_status="paid",
        amount_paid=600,
        paid_at=now - timedelta(days=25),
        membership_expires_at=now + timedelta(days=5),
        payment_reference="pay_123",
    )
    old_paid = Registration(
        user_id=citizen.id,
        facility_id=fac.id,
        sport_id=sport.id,
        doctor_letter_path="letters/old.pdf",
        status="approved",
        payment_status="paid",
        amount_paid=600,
        paid_at=now - timedelta(days=200),
        membership_expires_at=now - timedelta(days=170),
        payment_reference="pay_old",
    )
    db.add_all([recent_paid, old_paid])
    db.commit()

    receipt = get_registration_receipt(recent_paid.id, db=db, current_user=citizen)
    assert receipt.receipt_number.startswith("PG-")
    assert receipt.amount_paid == 600.0
    assert get_registration_receipt(recent_paid.id, db=db, current_user=mgr).receipt_number == receipt.receipt_number
    with pytest.raises(HTTPException) as exc_other:
        get_registration_receipt(recent_paid.id, db=db, current_user=other_mgr)
    assert exc_other.value.status_code == 403

    # Old cert (>= 180 days) cannot renew without new file
    with pytest.raises(HTTPException) as exc_old:
        asyncio.run(renew_registration(old_paid.id, doctor_letter=None, db=db, current_user=citizen))
    assert exc_old.value.status_code == 400

    # Recent cert (< 180 days) renews in one click
    renewed = asyncio.run(renew_registration(recent_paid.id, doctor_letter=None, db=db, current_user=citizen))
    assert renewed.doctor_letter_path == "letters/recent.pdf"
    assert renewed.status == "pending"

    # Suspend recent_paid -> blocks check-in and appears in notices
    suspended = suspend_registration(
        recent_paid.id,
        SuspendRegistrationRequest(reason="Pool safety violation"),
        db=db,
        admin=mgr,
    )
    assert suspended.status == "suspended"
    month = utc_now().astimezone(SPORTS_TIMEZONE).strftime("%Y-%m")
    calendar = compute_monthly_attendance(db, recent_paid, month_str=month)
    today_local = utc_now().astimezone(SPORTS_TIMEZONE).date()
    today_cell = next(day for day in calendar.days if day.date == today_local)
    assert today_cell.status == "not_member"

    with pytest.raises(HTTPException) as exc_checkin:
        _create_checkin_record(
            AttendanceCreate(facility_id=fac.id, sport_id=sport.id),
            db=db,
            current_user=citizen,
            verification_method="staff_manual",
        )
    assert exc_checkin.value.status_code == 403
    assert "Pool safety violation" in exc_checkin.value.detail
