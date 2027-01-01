import uuid
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload
from app.core.db import get_db
from app.core.config import settings
from app.core.audit import add_audit_log
from app.core.upload_validation import sanitize_face_image
from app.core.memberships import SPORTS_TIMEZONE, utc_now
from app.core.rate_limit import check_user_rate_limit
from app.core.face_recognition import (
    FaceModelError,
    FaceImageError,
    FaceReferenceError,
    encode_face_reference,
    face_reference_file,
    identify_face,
    is_encrypted_face_reference,
)
from app.models.attendance import Attendance
from app.models.holiday import FacilityHoliday
from app.models.registration import Registration
from app.models.sport import DEFAULT_OPERATING_DAYS, Sport
from app.models.user import User
from app.core.attendance_calendar import compute_monthly_attendance
from app.schemas.attendance import (
    AttendanceCreate,
    AttendanceRead,
    KioskAttendanceResult,
    KioskMemberRead,
    ManualEntryCorrectionRequest,
    MonthlyAttendanceResponse,
    TodayMemberStatus,
    TodaySportBoard,
    UndoEntryRequest,
)
from app.api.deps import get_current_user, get_current_admin, COMPLEX_MANAGER_ROLES

router = APIRouter(prefix="/attendance", tags=["attendance"])
MAX_FACE_UPLOAD_SIZE = 2 * 1024 * 1024


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _close_expired_sessions(db: Session, user_id: uuid.UUID, now: datetime) -> None:
    latest_times = db.query(
        Attendance.facility_id.label("facility_id"),
        Attendance.sport_id.label("sport_id"),
        func.max(Attendance.timestamp).label("timestamp")
    ).filter(
        Attendance.user_id == user_id
    ).group_by(
        Attendance.facility_id,
        Attendance.sport_id
    ).subquery()

    latest_logs = db.query(Attendance).options(
        joinedload(Attendance.sport)
    ).join(
        latest_times,
        and_(
            Attendance.facility_id == latest_times.c.facility_id,
            Attendance.sport_id == latest_times.c.sport_id,
            Attendance.timestamp == latest_times.c.timestamp
        )
    ).filter(
        Attendance.user_id == user_id,
        Attendance.type == "in"
    ).all()

    now_utc = _as_utc(now)
    for log in latest_logs:
        if not log.sport.end_time:
            continue
        checkin_local = _as_utc(log.timestamp).astimezone(SPORTS_TIMEZONE)
        end_local = datetime.combine(
            checkin_local.date(),
            log.sport.end_time,
            tzinfo=SPORTS_TIMEZONE
        )
        end_utc = end_local.astimezone(timezone.utc)
        if end_utc <= now_utc:
            record = Attendance(
                user_id=user_id,
                facility_id=log.facility_id,
                sport_id=log.sport_id,
                type="out",
                timestamp=end_utc
            )
            db.add(record)
            db.flush()
            add_audit_log(
                db, None, "kiosk_attendance", "attendance", record.id, None,
                {
                    "user_id": user_id,
                    "facility_id": log.facility_id,
                    "sport_id": log.sport_id,
                    "verification_method": "scheduled_checkout",
                }
            )
    db.commit()


def _get_sport_for_attendance(db: Session, attendance_in: AttendanceCreate) -> Sport:
    sport = db.query(Sport).filter(
        Sport.id == attendance_in.sport_id,
        Sport.facility_id == attendance_in.facility_id
    ).first()
    if not sport:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sport not found")
    if sport.start_time is None or sport.end_time is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This sport's attendance schedule has not been configured."
        )
    return sport


def _validate_checkin_window(sport: Sport, now: datetime) -> None:
    local_now = _as_utc(now).astimezone(SPORTS_TIMEZONE)
    if not sport.start_time <= local_now.time().replace(tzinfo=None) < sport.end_time:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Check-in is only available during this sport's "
                f"{sport.start_time.strftime('%H:%M')}-{sport.end_time.strftime('%H:%M')} "
                "IST session."
            )
        )


def _create_checkin_record(
    attendance_in: AttendanceCreate,
    db: Session,
    current_user: User,
    verification_method: str,
    request: Optional[Request] = None,
    actor_id: Optional[uuid.UUID] = None,
):
    now = datetime.now(timezone.utc)
    registration = db.query(Registration).filter(
        Registration.user_id == current_user.id,
        Registration.facility_id == attendance_in.facility_id,
        Registration.sport_id == attendance_in.sport_id,
        Registration.status == "approved",
        Registration.payment_status == "paid",
        Registration.membership_expires_at > utc_now()
    ).first()

    if not registration:
        suspended = db.query(Registration).filter(
            Registration.user_id == current_user.id,
            Registration.facility_id == attendance_in.facility_id,
            Registration.sport_id == attendance_in.sport_id,
            Registration.status == "suspended",
        ).order_by(Registration.suspended_at.desc()).first()
        if suspended:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Membership suspended: {suspended.suspension_reason or 'Contact complex manager.'}",
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Payment is required before check-in. Get approval and complete payment first."
        )

    _close_expired_sessions(db, current_user.id, now)
    sport = _get_sport_for_attendance(db, attendance_in)
    _validate_checkin_window(sport, now)
    last_log = db.query(Attendance).filter(
        Attendance.user_id == current_user.id,
        Attendance.facility_id == attendance_in.facility_id,
        Attendance.sport_id == attendance_in.sport_id
    ).order_by(Attendance.timestamp.desc()).first()
    if last_log and last_log.type == "in":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You are already checked in for this sport."
        )

    record = Attendance(
        user_id=current_user.id,
        facility_id=attendance_in.facility_id,
        sport_id=attendance_in.sport_id,
        type="in",
        verification_method=verification_method,
        recorded_by_user_id=actor_id,
        timestamp=now
    )
    db.add(record)
    add_audit_log(
        db, request, "kiosk_attendance", "attendance", record.id, actor_id,
        {
            "user_id": current_user.id,
            "facility_id": attendance_in.facility_id,
            "sport_id": attendance_in.sport_id,
            "verification_method": verification_method,
        }
    )
    db.commit()
    db.refresh(record)
    return db.query(Attendance).options(
        joinedload(Attendance.user),
        joinedload(Attendance.facility),
        joinedload(Attendance.sport)
    ).filter(Attendance.id == record.id).first()


def _require_assigned_complex_manager(admin: User, facility_id: uuid.UUID) -> None:
    if admin.role != "complex_manager":
        raise HTTPException(status_code=403, detail="Only complex managers can operate the entry kiosk.")
    if admin.facility_id != facility_id:
        raise HTTPException(
            status_code=403,
            detail="This kiosk can only record attendance at its assigned complex."
        )


def _kiosk_result(record: Attendance, user: User) -> dict:
    return {
        "attendance_id": record.id,
        "user_id": user.id,
        "full_name": user.full_name,
        "facility_name": record.facility.name,
        "sport_name": record.sport.name,
        "timestamp": record.timestamp,
        "verification_method": record.verification_method
    }


@router.get("/face/status")
def face_enrollment_status(
    current_user: User = Depends(get_current_user)
):
    """Citizen: Check whether an opted-in face reference is enrolled."""
    has_consent = bool(current_user.face_reference_path and current_user.face_consent_at)
    reference_path = (
        face_reference_file(current_user.face_reference_path)
        if has_consent
        else None
    )
    reference_data = (
        reference_path.read_bytes()
        if reference_path and reference_path.is_file()
        else b""
    )
    is_current_format = bool(
        current_user.face_reference_path
        and current_user.face_reference_path.endswith(".bin")
        and is_encrypted_face_reference(reference_data)
    )
    reference_exists = bool(reference_data)
    return {
        "enrolled": reference_exists and is_current_format,
        "needs_reenrollment": reference_exists and not is_current_format
    }


@router.post("/face/reference", status_code=status.HTTP_204_NO_CONTENT)
async def replace_face_reference(
    face_consent: bool = Form(...),
    face_photo: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None
):
    """Citizen: Explicitly opt in or replace an older face reference."""
    if not face_consent:
        await face_photo.close()
        raise HTTPException(status_code=400, detail="Explicit face-recognition consent is required.")

    try:
        contents = await face_photo.read(MAX_FACE_UPLOAD_SIZE + 1)
    finally:
        await face_photo.close()
    if len(contents) > MAX_FACE_UPLOAD_SIZE:
        raise HTTPException(status_code=400, detail="Face selfie must be 2 MiB or smaller.")
    try:
        _, contents = sanitize_face_image(face_photo.filename, contents)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    try:
        reference = encode_face_reference(contents)
    except FaceImageError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except FaceModelError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    settings.private_face_path.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4()}.bin"
    new_reference_path = face_reference_file(filename)
    new_reference_path.write_bytes(reference)

    previous_filename = current_user.face_reference_path
    current_user.face_reference_path = filename
    current_user.face_consent_at = datetime.now(timezone.utc)
    add_audit_log(
        db, request, "face_enrol", "user", current_user.id, current_user.id
    )
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        new_reference_path.unlink(missing_ok=True)
        raise

    if previous_filename and Path(previous_filename).name == previous_filename:
        face_reference_file(previous_filename).unlink(missing_ok=True)


@router.delete("/face/reference", status_code=status.HTTP_204_NO_CONTENT)
def delete_face_reference(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None
):
    """Citizen: Withdraw face-recognition consent and delete the stored reference."""
    filename = current_user.face_reference_path
    current_user.face_reference_path = None
    current_user.face_consent_at = None
    add_audit_log(
        db, request, "face_delete", "user", current_user.id, current_user.id
    )
    db.commit()
    if filename:
        face_reference_file(filename).unlink(missing_ok=True)


@router.get("/my/monthly", response_model=MonthlyAttendanceResponse)
def get_my_monthly_attendance(
    registration_id: uuid.UUID = Query(...),
    month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Citizen: Get monthly attendance calendar with computed absent/holiday/closed statuses."""
    registration = (
        db.query(Registration)
        .options(joinedload(Registration.sport), joinedload(Registration.facility))
        .filter(Registration.id == registration_id)
        .first()
    )
    if not registration or registration.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Registration not found.",
        )
    try:
        return compute_monthly_attendance(db, registration, month_str=month)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/kiosk/members", response_model=List[KioskMemberRead])
def list_kiosk_members(
    facility_id: uuid.UUID,
    sport_id: uuid.UUID,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """Complex-manager fallback list for manager-verified entry."""
    check_user_rate_limit(None, "kiosk", admin.id, 60, 60)
    _require_assigned_complex_manager(admin, facility_id)
    _get_sport_for_attendance(
        db,
        AttendanceCreate(facility_id=facility_id, sport_id=sport_id)
    )
    registrations = db.query(Registration).join(
        User,
        User.id == Registration.user_id
    ).filter(
        Registration.facility_id == facility_id,
        Registration.sport_id == sport_id,
        Registration.status == "approved",
        Registration.payment_status == "paid",
        Registration.membership_expires_at > utc_now(),
        User.is_active.is_(True)
    ).all()
    members = []
    seen_user_ids = set()
    for registration in registrations:
        user = registration.user
        if user.id in seen_user_ids:
            continue
        members.append({
            "registration_id": registration.id,
            "user_id": user.id,
            "full_name": user.full_name,
        })
        seen_user_ids.add(user.id)
    return members


@router.post("/kiosk/in", response_model=KioskAttendanceResult, status_code=status.HTTP_201_CREATED)
async def kiosk_face_check_in(
    facility_id: uuid.UUID = Form(...),
    sport_id: uuid.UUID = Form(...),
    face_photo: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
    request: Request = None
):
    """Complex-manager kiosk: identify an enrolled member for the chosen sport."""
    check_user_rate_limit(None, "kiosk", admin.id, 60, 60)
    _require_assigned_complex_manager(admin, facility_id)

    attendance_in = AttendanceCreate(facility_id=facility_id, sport_id=sport_id)
    sport = _get_sport_for_attendance(db, attendance_in)
    _validate_checkin_window(sport, datetime.now(timezone.utc))

    registrations = db.query(Registration).join(
        User,
        User.id == Registration.user_id
    ).options(
        joinedload(Registration.user)
    ).filter(
        Registration.facility_id == facility_id,
        Registration.sport_id == sport_id,
        Registration.status == "approved",
        Registration.payment_status == "paid",
        Registration.membership_expires_at > utc_now(),
        User.face_reference_path.isnot(None),
        User.face_consent_at.isnot(None),
        User.is_active.is_(True)
    ).all()
    candidates = []
    references = []
    seen_user_ids = set()
    for registration in registrations:
        if registration.user.id in seen_user_ids:
            continue
        filename = registration.user.face_reference_path
        if not filename or not filename.endswith(".bin"):
            continue
        reference_path = face_reference_file(filename)
        if reference_path.is_file():
            reference_data = reference_path.read_bytes()
            if not is_encrypted_face_reference(reference_data):
                continue
            candidates.append(registration.user)
            references.append(reference_data)
            seen_user_ids.add(registration.user.id)
    if not candidates:
        raise HTTPException(
            status_code=409,
            detail=(
                "No usable encrypted face references are available for this sport. "
                "Enroll members or migrate existing face templates."
            )
        )

    contents = await face_photo.read(MAX_FACE_UPLOAD_SIZE + 1)
    await face_photo.close()
    if len(contents) > MAX_FACE_UPLOAD_SIZE:
        raise HTTPException(status_code=400, detail="Camera image must be 2 MiB or smaller.")
    try:
        match = identify_face(contents, references)
    except FaceImageError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except FaceReferenceError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except FaceModelError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    if match is None:
        raise HTTPException(status_code=404, detail="No confident face match found.")

    matched_user = candidates[match[0]]
    record = _create_checkin_record(
        attendance_in,
        db,
        matched_user,
        "face_kiosk",
        request,
        admin.id
    )
    return _kiosk_result(record, matched_user)

@router.get("/my", response_model=List[AttendanceRead])
def get_my_attendance(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Citizen: View my recent attendance logs."""
    _close_expired_sessions(db, current_user.id, datetime.now(timezone.utc))
    logs = db.query(Attendance).options(
        joinedload(Attendance.facility),
        joinedload(Attendance.sport)
    ).filter(Attendance.user_id == current_user.id).order_by(Attendance.timestamp.desc()).limit(100).all()
    return logs

@router.get("/report", response_model=List[AttendanceRead])
def get_attendance_report(
    facility_id: Optional[uuid.UUID] = Query(None),
    sport_id: Optional[uuid.UUID] = Query(None),
    user_id: Optional[uuid.UUID] = Query(None),
    type: Optional[str] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """Admin: Query attendance logs with filters."""
    query = db.query(Attendance).options(
        joinedload(Attendance.user),
        joinedload(Attendance.facility),
        joinedload(Attendance.sport)
    )
    if facility_id:
        query = query.filter(Attendance.facility_id == facility_id)
    if sport_id:
        query = query.filter(Attendance.sport_id == sport_id)
    if user_id:
        query = query.filter(Attendance.user_id == user_id)
    if type:
        query = query.filter(Attendance.type == type)
    if date_from and date_to and date_to < date_from:
        raise HTTPException(status_code=422, detail="End date must be on or after start date.")
    if date_from:
        query = query.filter(
            Attendance.timestamp >= datetime.combine(
                date_from, time.min, tzinfo=SPORTS_TIMEZONE
            ).astimezone(timezone.utc)
        )
    if date_to:
        query = query.filter(
            Attendance.timestamp < datetime.combine(
                date_to + timedelta(days=1), time.min, tzinfo=SPORTS_TIMEZONE
            ).astimezone(timezone.utc)
        )
    if admin.role in COMPLEX_MANAGER_ROLES:
        if not admin.facility_id:
            return []
        query = query.filter(Attendance.facility_id == admin.facility_id)

    return query.order_by(Attendance.timestamp.desc()).limit(300).all()


@router.get("/manager/today", response_model=List[TodaySportBoard])
def get_manager_today_board(
    sport_id: Optional[uuid.UUID] = Query(None),
    facility_id: Optional[uuid.UUID] = Query(None),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """Complex Manager / Super Admin: Today's roll per sport (expected, arrived, not arrived)."""
    now_utc = utc_now()
    now_ist = now_utc.astimezone(SPORTS_TIMEZONE)
    today_ist = now_ist.date()
    today_start_utc = datetime.combine(today_ist, time.min, tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc)
    today_end_utc = today_start_utc + timedelta(days=1)

    target_facility_id = admin.facility_id if admin.role in COMPLEX_MANAGER_ROLES else facility_id
    if admin.role in COMPLEX_MANAGER_ROLES and not target_facility_id:
        raise HTTPException(
            status_code=403,
            detail="You are not assigned to a complex, contact head office.",
        )

    sport_query = db.query(Sport).options(joinedload(Sport.facility))
    if target_facility_id:
        sport_query = sport_query.filter(Sport.facility_id == target_facility_id)
    if sport_id:
        sport_query = sport_query.filter(Sport.id == sport_id)
    sports = sport_query.order_by(Sport.name.asc()).all()
    if not sports:
        return []

    facility_ids = {s.facility_id for s in sports}
    holidays = (
        db.query(FacilityHoliday)
        .filter(
            FacilityHoliday.date == today_ist,
            or_(
                FacilityHoliday.facility_id.is_(None),
                FacilityHoliday.facility_id.in_(facility_ids),
            ),
        )
        .all()
    )
    global_holiday = next((h for h in holidays if h.facility_id is None), None)
    facility_holidays = {h.facility_id: h for h in holidays if h.facility_id is not None}

    boards: List[TodaySportBoard] = []
    search_lower = search.strip().lower() if search else None

    for sport in sports:
        op_days = list(sport.operating_days) if sport.operating_days is not None else list(DEFAULT_OPERATING_DAYS)
        is_operating = today_ist.weekday() in op_days
        holiday = facility_holidays.get(sport.facility_id) or global_holiday
        is_holiday = holiday is not None

        active_regs = (
            db.query(Registration)
            .options(joinedload(Registration.user))
            .filter(
                Registration.facility_id == sport.facility_id,
                Registration.sport_id == sport.id,
                Registration.status == "approved",
                Registration.payment_status == "paid",
                Registration.membership_expires_at > now_utc,
            )
            .all()
        )

        today_logs = (
            db.query(Attendance)
            .filter(
                Attendance.facility_id == sport.facility_id,
                Attendance.sport_id == sport.id,
                Attendance.type == "in",
                Attendance.timestamp >= today_start_utc,
                Attendance.timestamp < today_end_utc,
            )
            .order_by(Attendance.timestamp.asc())
            .all()
        )
        log_by_user = {}
        for log in today_logs:
            if log.user_id not in log_by_user:
                log_by_user[log.user_id] = log

        members: List[TodayMemberStatus] = []
        arrived_total = 0
        expected_total = 0
        for reg in active_regs:
            user = reg.user
            if not user or not user.is_active:
                continue
            expected_total += 1
            log = log_by_user.get(user.id)
            if log is not None:
                arrived_total += 1
            if search_lower:
                name_match = (user.full_name or "").lower().find(search_lower) >= 0
                email_match = user.email.lower().find(search_lower) >= 0
                if not name_match and not email_match:
                    continue
            members.append(
                TodayMemberStatus(
                    registration_id=reg.id,
                    user_id=user.id,
                    full_name=user.full_name,
                    email=user.email,
                    arrived=log is not None,
                    attendance_id=log.id if log else None,
                    entry_time=_as_utc(log.timestamp).astimezone(SPORTS_TIMEZONE).strftime("%H:%M") if log else None,
                    verification_method=log.verification_method if log else None,
                )
            )

        boards.append(
            TodaySportBoard(
                sport_id=sport.id,
                sport_name=sport.name,
                facility_id=sport.facility_id,
                facility_name=sport.facility.name if sport.facility else "Complex",
                start_time=sport.start_time,
                end_time=sport.end_time,
                operating_days=op_days,
                is_operating_day=is_operating,
                is_holiday=is_holiday,
                holiday_reason=holiday.reason if holiday else None,
                is_temporarily_closed=bool(sport.is_temporarily_closed),
                closure_reason=sport.closure_reason,
                expected_count=expected_total,
                arrived_count=arrived_total,
                not_arrived_count=max(0, expected_total - arrived_total),
                members=members,
            )
        )

    return boards


@router.post("/manager/manual-entry", response_model=AttendanceRead)
def manager_manual_entry_correction(
    body: ManualEntryCorrectionRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
    request: Request = None,
):
    """Manager: Record a manual entry on Today's board with a required reason (audit-logged)."""
    reg = (
        db.query(Registration)
        .options(joinedload(Registration.user), joinedload(Registration.facility), joinedload(Registration.sport))
        .filter(Registration.id == body.registration_id)
        .first()
    )
    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found.")
    if admin.role in COMPLEX_MANAGER_ROLES and reg.facility_id != admin.facility_id:
        raise HTTPException(status_code=403, detail="You can only manage attendance for your assigned complex.")
    if admin.role != "complex_manager":
        raise HTTPException(status_code=403, detail="Only complex managers can record manual entries.")
    if not body.identity_verified:
        raise HTTPException(
            status_code=400,
            detail="Confirm that you verified the member in person before recording manual entry.",
        )
    now_utc = utc_now()
    if reg.status != "approved" or reg.payment_status != "paid" or not reg.membership_expires_at or _as_utc(reg.membership_expires_at) <= now_utc:
        raise HTTPException(status_code=403, detail="Member does not have an active paid membership.")

    today_ist = now_utc.astimezone(SPORTS_TIMEZONE).date()
    today_start_utc = datetime.combine(today_ist, time.min, tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc)
    today_end_utc = today_start_utc + timedelta(days=1)

    existing = db.query(Attendance).filter(
        Attendance.user_id == reg.user_id,
        Attendance.facility_id == reg.facility_id,
        Attendance.sport_id == reg.sport_id,
        Attendance.type == "in",
        Attendance.timestamp >= today_start_utc,
        Attendance.timestamp < today_end_utc,
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Entry is already recorded for this member today.")

    record = Attendance(
        user_id=reg.user_id,
        facility_id=reg.facility_id,
        sport_id=reg.sport_id,
        type="in",
        verification_method="staff_manual",
        recorded_by_user_id=admin.id,
        timestamp=now_utc,
    )
    db.add(record)
    db.flush()
    add_audit_log(
        db,
        request,
        action="attendance_manual_entry",
        target_type="attendance",
        target_id=record.id,
        actor_id=admin.id,
        metadata={
            "user_id": reg.user_id,
            "facility_id": reg.facility_id,
            "sport_id": reg.sport_id,
            "reason": body.reason,
        },
    )
    db.commit()
    db.refresh(record)
    return record


@router.post("/manager/entries/{attendance_id}/undo", status_code=status.HTTP_204_NO_CONTENT)
def undo_same_day_entry(
    attendance_id: uuid.UUID,
    body: UndoEntryRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
    request: Request = None,
):
    """Manager: Undo a wrong entry recorded today (IST) with a required reason (audit-logged)."""
    record = db.query(Attendance).filter(Attendance.id == attendance_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Attendance record not found.")
    if admin.role in COMPLEX_MANAGER_ROLES and record.facility_id != admin.facility_id:
        raise HTTPException(status_code=403, detail="You can only undo entries for your assigned complex.")
    if admin.role != "complex_manager":
        raise HTTPException(status_code=403, detail="Only complex managers can undo attendance entries.")

    today_ist = utc_now().astimezone(SPORTS_TIMEZONE).date()
    record_date_ist = _as_utc(record.timestamp).astimezone(SPORTS_TIMEZONE).date()
    if record_date_ist != today_ist:
        raise HTTPException(status_code=400, detail="Only same-day entries can be undone.")

    add_audit_log(
        db,
        request,
        action="attendance_undo",
        target_type="attendance",
        target_id=record.id,
        actor_id=admin.id,
        metadata={
            "user_id": record.user_id,
            "facility_id": record.facility_id,
            "sport_id": record.sport_id,
            "reason": body.reason,
        },
    )
    db.delete(record)
    db.commit()
    return None


@router.get("/register")
def get_manager_attendance_register(
    sport_id: uuid.UUID,
    month: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    manager: User = Depends(get_current_admin),
):
    """Monthly attendance register limited to the assigned complex."""
    if manager.role != "complex_manager":
        raise HTTPException(status_code=403, detail="Only complex managers can view this register.")
    if not manager.facility_id:
        raise HTTPException(
            status_code=403,
            detail="You are not assigned to a complex, contact head office.",
        )
    sport = db.query(Sport).options(joinedload(Sport.facility)).filter(
        Sport.id == sport_id,
        Sport.facility_id == manager.facility_id,
    ).first()
    if not sport:
        raise HTTPException(status_code=404, detail="Sport not found.")
    try:
        year, month_number = (int(value) for value in month.split("-"))
        month_start = date(year, month_number, 1)
        next_month_start = (
            date(year + 1, 1, 1)
            if month_number == 12
            else date(year, month_number + 1, 1)
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Month must be a valid YYYY-MM date.") from error

    registrations = db.query(Registration).options(
        joinedload(Registration.user),
        joinedload(Registration.sport),
        joinedload(Registration.facility),
    ).filter(
        Registration.facility_id == manager.facility_id,
        Registration.sport_id == sport.id,
        Registration.payment_status == "paid",
        Registration.paid_at < datetime.combine(next_month_start, time.min, tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc),
        Registration.membership_expires_at >= datetime.combine(month_start, time.min, tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc),
    ).order_by(Registration.created_at.asc()).all()

    rows = []
    for registration in registrations:
        calendar = compute_monthly_attendance(db, registration, month_str=month)
        rows.append({
            "registration_id": str(registration.id),
            "user_id": str(registration.user_id),
            "full_name": registration.user.full_name if registration.user else None,
            "days": [day.model_dump(mode="json") for day in calendar.days],
            "summary": calendar.summary.model_dump(mode="json"),
        })
    return {
        "sport_id": str(sport.id),
        "sport_name": sport.name,
        "facility_id": str(sport.facility_id),
        "facility_name": sport.facility.name if sport.facility else "Complex",
        "month": month,
        "rows": rows,
    }
