import uuid
from datetime import date, datetime, time, timedelta, timezone

import pytest
from fastapi import HTTPException, Response
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request

from app.api.deps import get_current_user
from app.api.v1.admin import (
    create_manager,
    get_admin_overview,
    get_admin_reports,
    get_member_detail,
    get_member_monthly_attendance,
    list_managers,
    update_user_active_status,
)
from app.api.v1.attendance import (
    get_attendance_report,
    get_manager_attendance_register,
    manager_manual_entry_correction,
    undo_same_day_entry,
)
from app.api.v1.auth import set_temporary_password
from app.api.v1.registrations import (
    approve_registration,
    get_registration_letter,
    list_manager_applications,
    suspend_registration,
)
from app.core.attendance_calendar import compute_monthly_attendance
from app.core.db import Base
from app.core.memberships import SPORTS_TIMEZONE, utc_now
from app.core.security import create_access_token, verify_password
from app.models.attendance import Attendance
from app.models.facility import Facility
from app.models.registration import Registration
from app.models.security import AuditLog, RefreshToken
from app.models.sport import Sport
from app.models.user import User
from app.schemas.attendance import ManualEntryCorrectionRequest, UndoEntryRequest
from app.schemas.auth import (
    ManagerCreate,
    SetPassword,
    UserActiveUpdate,
)
from app.schemas.registration import SuspendRegistrationRequest


def _make_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine)()


def _request(path: str) -> Request:
    return Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "https",
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "headers": [(b"host", b"testserver")],
            "client": ("127.0.0.1", 50000),
            "server": ("testserver", 443),
        }
    )


def test_manager_creation_password_gate_and_case_insensitive_duplicate():
    db = _make_db()
    facility = Facility(name="Vastral", address="Ahmedabad")
    super_admin = User(
        email="admin@example.com",
        hashed_password="hash",
        role="super_admin",
    )
    db.add_all([facility, super_admin])
    db.commit()
    db.refresh(facility)
    db.refresh(super_admin)

    created = create_manager(
        ManagerCreate(
            full_name="Ramesh Patel",
            email="Manager@Example.com",
            facility_id=facility.id,
        ),
        db=db,
        super_admin=super_admin,
    )
    manager = db.query(User).filter(User.email == "manager@example.com").one()
    temporary_password = created["temporary_password"]
    assert manager.must_change_password is True
    assert verify_password(temporary_password, manager.hashed_password)
    assert any(character.isalpha() for character in temporary_password)
    assert any(character.isdigit() for character in temporary_password)
    assert "temporary_password" not in db.query(AuditLog).one().metadata_json

    with pytest.raises(HTTPException) as duplicate:
        create_manager(
            ManagerCreate(
                full_name="Duplicate",
                email="MANAGER@example.com",
                facility_id=facility.id,
            ),
            db=db,
            super_admin=super_admin,
        )
    assert duplicate.value.status_code == 409

    with pytest.raises(HTTPException) as missing_complex:
        create_manager(
            ManagerCreate(
                full_name="No Complex",
                email="other@example.com",
                facility_id=uuid.uuid4(),
            ),
            db=db,
            super_admin=super_admin,
        )
    assert missing_complex.value.status_code == 404
    with pytest.raises(ValidationError):
        ManagerCreate(full_name="No Complex", email="other@example.com")
    with pytest.raises(ValidationError):
        SetPassword(new_password="weak")

    old_token = create_access_token(str(manager.id), manager.token_version)
    with pytest.raises(HTTPException) as forced:
        get_current_user(_request("/api/v1/admin/managers"), db=db, token=old_token)
    assert forced.value.status_code == 403
    assert get_current_user(
        _request("/api/v1/auth/set-password"),
        db=db,
        token=old_token,
    ).id == manager.id

    old_refresh = RefreshToken(
        user_id=manager.id,
        family_id=uuid.uuid4(),
        token_hash="a" * 64,
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        family_expires_at=datetime.now(timezone.utc) + timedelta(days=2),
    )
    db.add(old_refresh)
    db.commit()

    result = set_temporary_password(
        SetPassword(new_password="NewSecurePass123"),
        request=_request("/api/v1/auth/set-password"),
        response=Response(),
        current_user=manager,
        db=db,
    )
    db.refresh(manager)
    db.refresh(old_refresh)
    assert result["user"].must_change_password is False
    assert verify_password("NewSecurePass123", manager.hashed_password)
    assert manager.token_version == 1
    assert old_refresh.revoked_at is not None
    with pytest.raises(HTTPException) as revoked:
        get_current_user(_request("/api/v1/auth/me"), db=db, token=old_token)
    assert revoked.value.status_code == 401


def test_managers_list_never_includes_citizens_and_super_admin_cannot_deactivate_self():
    db = _make_db()
    manager = User(email="manager@example.com", hashed_password="h", role="complex_manager")
    citizen = User(email="citizen@example.com", hashed_password="h", role="citizen")
    super_admin = User(email="admin@example.com", hashed_password="h", role="super_admin")
    db.add_all([manager, citizen, super_admin])
    db.commit()
    db.refresh(super_admin)

    result = list_managers(
        search=None,
        facility_id=None,
        is_active=None,
        offset=0,
        limit=25,
        db=db,
        _super_admin=super_admin,
    )
    assert result["total"] == 1
    assert [item["role"] for item in result["items"]] == ["complex_manager"]

    with pytest.raises(HTTPException) as deactivate:
        update_user_active_status(
            super_admin.id,
            UserActiveUpdate(is_active=False),
            db=db,
            super_admin=super_admin,
        )
    assert deactivate.value.status_code == 400
    assert "cannot deactivate your own account" in deactivate.value.detail


def test_manager_attendance_is_scoped_recorded_audited_and_undo_is_same_day():
    db = _make_db()
    facility_a = Facility(name="Vastral", address="Ahmedabad")
    facility_b = Facility(name="Bapunagar", address="Ahmedabad")
    manager_a = User(
        email="a@example.com",
        full_name="Manager A",
        hashed_password="h",
        role="complex_manager",
        facility=facility_a,
    )
    manager_b = User(
        email="b@example.com",
        hashed_password="h",
        role="complex_manager",
        facility=facility_b,
    )
    citizen = User(email="citizen@example.com", full_name="Amit Patel", hashed_password="h")
    sport_a = Sport(
        facility=facility_a,
        name="Swimming",
        monthly_price=500,
        start_time=datetime.strptime("06:00", "%H:%M").time(),
        end_time=datetime.strptime("22:00", "%H:%M").time(),
    )
    sport_b = Sport(
        facility=facility_b,
        name="Swimming",
        monthly_price=500,
        start_time=datetime.strptime("06:00", "%H:%M").time(),
        end_time=datetime.strptime("22:00", "%H:%M").time(),
    )
    db.add_all([manager_a, manager_b, citizen, sport_a, sport_b])
    db.flush()
    now = datetime.now(timezone.utc)
    registration = Registration(
        user_id=citizen.id,
        facility_id=facility_a.id,
        sport_id=sport_a.id,
        status="approved",
        payment_status="paid",
        paid_at=now - timedelta(days=1),
        membership_expires_at=now + timedelta(days=30),
    )
    db.add(registration)
    db.commit()

    with pytest.raises(HTTPException) as wrong_complex_register:
        get_manager_attendance_register(
            sport_id=sport_b.id,
            month=date.today().strftime("%Y-%m"),
            db=db,
            manager=manager_a,
        )
    assert wrong_complex_register.value.status_code == 404

    with pytest.raises(HTTPException) as wrong_complex_entry:
        manager_manual_entry_correction(
            ManualEntryCorrectionRequest(
                registration_id=registration.id,
                identity_verified=True,
                reason="Verified at the desk",
            ),
            db=db,
            admin=manager_b,
        )
    assert wrong_complex_entry.value.status_code == 403

    manager_manual_entry_correction(
        ManualEntryCorrectionRequest(
            registration_id=registration.id,
            identity_verified=True,
            reason="Face camera not working",
        ),
        db=db,
        admin=manager_a,
    )
    attendance = db.query(Attendance).one()
    assert attendance.recorded_by_user_id == manager_a.id
    calendar = compute_monthly_attendance(
        db,
        registration,
        month_str=date.today().strftime("%Y-%m"),
    )
    assert any(day.recorded_by_name == "Manager A" for day in calendar.days)
    manual_log = db.query(AuditLog).filter(AuditLog.action == "attendance_manual_entry").one()
    assert manual_log.metadata_json["reason"] == "Face camera not working"
    register = get_manager_attendance_register(
        sport_id=sport_a.id,
        month=date.today().strftime("%Y-%m"),
        db=db,
        manager=manager_a,
    )
    assert len(register["rows"]) == 1

    with pytest.raises(HTTPException) as wrong_complex_undo:
        undo_same_day_entry(
            attendance.id,
            UndoEntryRequest(reason="Wrong complex"),
            db=db,
            admin=manager_b,
        )
    assert wrong_complex_undo.value.status_code == 403

    undo_same_day_entry(
        attendance.id,
        UndoEntryRequest(reason="Wrong member selected"),
        db=db,
        admin=manager_a,
    )
    assert db.query(Attendance).count() == 0
    undo_log = db.query(AuditLog).filter(AuditLog.action == "attendance_undo").one()
    assert undo_log.metadata_json["reason"] == "Wrong member selected"

    old_attendance = Attendance(
        user_id=citizen.id,
        facility_id=facility_a.id,
        sport_id=sport_a.id,
        type="in",
        verification_method="face_kiosk",
        timestamp=now - timedelta(days=1),
    )
    db.add(old_attendance)
    db.commit()
    with pytest.raises(HTTPException) as old_entry:
        undo_same_day_entry(
            old_attendance.id,
            UndoEntryRequest(reason="Too late"),
            db=db,
            admin=manager_a,
        )
    assert old_entry.value.status_code == 400


def test_manager_cannot_read_or_mutate_another_complex_resources():
    db = _make_db()
    facility_a = Facility(name="Vastral", address="Ahmedabad")
    facility_b = Facility(name="Naroda", address="Ahmedabad")
    manager_a = User(
        email="manager-a@example.com",
        full_name="Manager A",
        hashed_password="h",
        role="complex_manager",
        facility=facility_a,
    )
    citizen = User(
        email="citizen-b@example.com",
        full_name="Citizen B",
        hashed_password="h",
        role="citizen",
    )
    sport_b = Sport(
        facility=facility_b,
        name="Swimming",
        monthly_price=500,
        start_time=time(6, 0),
        end_time=time(9, 0),
        capacity=20,
    )
    db.add_all([manager_a, citizen, sport_b])
    db.flush()
    registration_b = Registration(
        user_id=citizen.id,
        facility_id=facility_b.id,
        sport_id=sport_b.id,
        status="pending",
        payment_status="unpaid",
        doctor_letter_path="demo-certificate.pdf",
    )
    db.add(registration_b)
    db.commit()

    applications = list_manager_applications(db=db, manager=manager_a)
    assert applications["to_verify"] == []
    assert applications["approved_waiting_payment"] == []

    with pytest.raises(HTTPException) as detail:
        get_member_detail(citizen.id, db=db, admin=manager_a)
    assert detail.value.status_code == 403

    with pytest.raises(HTTPException) as calendar:
        get_member_monthly_attendance(
            citizen.id,
            registration_id=registration_b.id,
            month=date.today().strftime("%Y-%m"),
            db=db,
            admin=manager_a,
        )
    assert calendar.value.status_code == 403

    with pytest.raises(HTTPException) as approval:
        approve_registration(registration_b.id, db=db, admin=manager_a)
    assert approval.value.status_code == 403

    with pytest.raises(HTTPException) as suspension:
        suspend_registration(
            registration_b.id,
            SuspendRegistrationRequest(reason="Cross-complex test"),
            db=db,
            admin=manager_a,
        )
    assert suspension.value.status_code == 403

    with pytest.raises(HTTPException) as certificate:
        get_registration_letter(registration_b.id, db=db, current_user=manager_a)
    assert certificate.value.status_code == 403


def test_admin_overview_and_reports_apply_date_and_sport_filters():
    db = _make_db()
    facility = Facility(name="Vastral", address="Ahmedabad")
    super_admin = User(email="admin@example.com", hashed_password="h", role="super_admin")
    manager = User(
        email="manager@example.com",
        hashed_password="h",
        role="complex_manager",
        facility=facility,
    )
    first_member = User(email="first@example.com", full_name="First Member", hashed_password="h")
    second_member = User(email="second@example.com", full_name="Second Member", hashed_password="h")
    pending_member = User(email="pending@example.com", hashed_password="h")
    sport = Sport(
        facility=facility,
        name="Swimming",
        monthly_price=600,
        start_time=time(6, 0),
        end_time=time(22, 0),
        operating_days=[0, 1, 2, 3, 4, 5, 6],
    )
    db.add_all([super_admin, manager, first_member, second_member, pending_member, sport])
    db.flush()
    today = utc_now().astimezone(SPORTS_TIMEZONE).date()
    date_from = today - timedelta(days=5)
    paid_at = datetime.combine(date_from, time(10, 0), tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc)
    expiry = datetime.combine(today + timedelta(days=30), time(22, 0), tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc)
    old_membership = Registration(
        user_id=first_member.id,
        facility_id=facility.id,
        sport_id=sport.id,
        status="approved",
        payment_status="paid",
        amount_paid=600,
        paid_at=paid_at - timedelta(days=90),
        membership_expires_at=paid_at - timedelta(days=60),
        registration_month=(date_from - timedelta(days=90)).replace(day=1),
    )
    renewal = Registration(
        user_id=first_member.id,
        facility_id=facility.id,
        sport_id=sport.id,
        status="approved",
        payment_status="paid",
        amount_paid=600,
        paid_at=paid_at,
        membership_expires_at=expiry,
        registration_month=date_from.replace(day=1),
    )
    new_member = Registration(
        user_id=second_member.id,
        facility_id=facility.id,
        sport_id=sport.id,
        status="approved",
        payment_status="paid",
        amount_paid=600,
        paid_at=paid_at,
        membership_expires_at=expiry,
        registration_month=(date_from.replace(day=1) + timedelta(days=32)).replace(day=1),
    )
    pending = Registration(
        user_id=pending_member.id,
        facility_id=facility.id,
        sport_id=sport.id,
        status="pending",
        payment_status="unpaid",
        created_at=utc_now() - timedelta(days=4),
    )
    db.add_all([old_membership, renewal, new_member, pending])
    db.flush()
    db.add(
        Attendance(
            user_id=first_member.id,
            facility_id=facility.id,
            sport_id=sport.id,
            type="in",
            verification_method="face_kiosk",
            recorded_by_user_id=manager.id,
            timestamp=datetime.combine(today - timedelta(days=1), time(10, 0), tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc),
        )
    )
    db.commit()

    overview = get_admin_overview(
        date_from=date_from,
        date_to=today,
        facility_id=None,
        sport_id=sport.id,
        db=db,
        super_admin=super_admin,
    )
    assert overview["kpis"]["active_members"] == 2
    assert overview["kpis"]["income"] == 1200
    assert overview["kpis"]["new_members"] == 1
    assert overview["kpis"]["renewals"] == 1
    assert overview["kpis"]["pending_applications"] == 1
    assert overview["by_facility"][0]["warnings"] == [
        "1 pending application(s) older than 3 days"
    ]
    assert overview["by_sport"][0]["name"] == "Swimming"

    reports = get_admin_reports(
        date_from=date_from,
        date_to=today,
        facility_id=facility.id,
        sport_id=sport.id,
        db=db,
        admin=super_admin,
    )
    assert reports["income"]["total_income"] == 1200
    attendance_logs = get_attendance_report(
        facility_id=facility.id,
        sport_id=sport.id,
        user_id=None,
        type=None,
        date_from=today,
        date_to=today,
        db=db,
        admin=super_admin,
    )
    assert attendance_logs == []
