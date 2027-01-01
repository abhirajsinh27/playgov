from datetime import date, datetime, time, timedelta, timezone
import secrets
import string
from typing import List, Dict, Any, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, or_
from sqlalchemy.exc import SQLAlchemyError
from app.core.db import get_db
from app.core.attendance_calendar import compute_monthly_attendance
from app.core.memberships import SPORTS_TIMEZONE, utc_now
from app.core.audit import add_audit_log
from app.core.security import get_password_hash
from app.models.user import User
from app.models.facility import Facility
from app.models.sport import Sport
from app.models.registration import Registration
from app.models.attendance import Attendance
from app.models.security import AuditLog, RefreshToken
from app.schemas.auth import (
    ManagerCreate,
    ManagerUpdate,
    UserActiveUpdate,
    UserRead,
)
from app.schemas.audit import AuditLogRead
from app.schemas.attendance import MonthlyAttendanceResponse
from app.schemas.registration import RegistrationRead
from app.api.deps import get_current_admin, get_current_super_admin, COMPLEX_MANAGER_ROLES

router = APIRouter(prefix="/admin", tags=["admin"])


def _temporary_password() -> str:
    alphabet = string.ascii_letters + string.digits + "-_"
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(24))
        if any(character.isalpha() for character in password) and any(character.isdigit() for character in password):
            return password


@router.get("/managers")
def list_managers(
    search: Optional[str] = Query(None, max_length=200),
    facility_id: Optional[uuid.UUID] = Query(None),
    is_active: Optional[bool] = Query(None),
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
    _super_admin: User = Depends(get_current_super_admin),
):
    query = db.query(User, Facility.name.label("facility_name")).outerjoin(
        Facility, Facility.id == User.facility_id
    ).filter(User.role == "complex_manager")
    if search:
        search_pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(User.full_name.ilike(search_pattern), User.email.ilike(search_pattern))
        )
    if facility_id:
        query = query.filter(User.facility_id == facility_id)
    if is_active is not None:
        query = query.filter(User.is_active.is_(is_active))
    total = query.count()
    results = query.order_by(User.full_name.asc(), User.email.asc()).offset(offset).limit(limit).all()
    return {
        "items": [
            {
                **UserRead.model_validate(user).model_dump(mode="json"),
                "facility_name": facility_name,
            }
            for user, facility_name in results
        ],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@router.post("/managers", status_code=status.HTTP_201_CREATED)
def create_manager(
    manager_in: ManagerCreate,
    db: Session = Depends(get_db),
    super_admin: User = Depends(get_current_super_admin),
    request: Request = None,
):
    email = str(manager_in.email).strip().lower()
    if db.query(User.id).filter(User.email.ilike(email)).first():
        raise HTTPException(status_code=409, detail="A user with this email already exists.")
    facility = db.query(Facility).filter(Facility.id == manager_in.facility_id).first()
    if facility is None:
        raise HTTPException(status_code=404, detail="Complex not found.")

    temporary_password = _temporary_password()
    manager = User(
        email=email,
        hashed_password=get_password_hash(temporary_password),
        full_name=manager_in.full_name,
        role="complex_manager",
        facility_id=facility.id,
        is_active=True,
        must_change_password=True,
    )
    db.add(manager)
    db.flush()
    add_audit_log(
        db,
        request,
        "manager_create",
        "user",
        manager.id,
        super_admin.id,
        {"facility_id": facility.id},
    )
    db.commit()
    db.refresh(manager)
    return {
        **UserRead.model_validate(manager).model_dump(mode="json"),
        "facility_name": facility.name,
        "temporary_password": temporary_password,
    }


@router.patch("/managers/{manager_id}")
def update_manager(
    manager_id: uuid.UUID,
    manager_in: ManagerUpdate,
    db: Session = Depends(get_db),
    super_admin: User = Depends(get_current_super_admin),
    request: Request = None,
):
    manager = db.query(User).filter(
        User.id == manager_id,
        User.role == "complex_manager",
    ).first()
    if manager is None:
        raise HTTPException(status_code=404, detail="Complex manager not found.")
    updates = manager_in.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=422, detail="At least one manager field is required.")
    warning = None
    previous_facility_id = manager.facility_id
    if "facility_id" in updates:
        facility = db.query(Facility).filter(Facility.id == updates["facility_id"]).first()
        if facility is None:
            raise HTTPException(status_code=404, detail="Complex not found.")
        if manager.facility_id != facility.id:
            manager.facility_id = facility.id
            manager.token_version += 1
            db.query(RefreshToken).filter(
                RefreshToken.user_id == manager.id,
                RefreshToken.revoked_at.is_(None),
            ).update({RefreshToken.revoked_at: utc_now()}, synchronize_session=False)
    if "full_name" in updates:
        manager.full_name = updates["full_name"]
    add_audit_log(
        db,
        request,
        "manager_update",
        "user",
        manager.id,
        super_admin.id,
        {"fields": sorted(updates)},
    )
    db.commit()
    db.refresh(manager)
    if previous_facility_id and previous_facility_id != manager.facility_id:
        remaining_managers = db.query(User.id).filter(
            User.role == "complex_manager",
            User.is_active.is_(True),
            User.facility_id == previous_facility_id,
        ).count()
        if remaining_managers == 0:
            warning = "This complex will have no active manager."
    return {
        **UserRead.model_validate(manager).model_dump(mode="json"),
        "warning": warning,
    }


@router.patch("/managers/{manager_id}/active")
def update_manager_active_status(
    manager_id: uuid.UUID,
    status_in: UserActiveUpdate,
    db: Session = Depends(get_db),
    super_admin: User = Depends(get_current_super_admin),
    request: Request = None,
):
    manager = db.query(User).filter(
        User.id == manager_id,
        User.role == "complex_manager",
    ).first()
    if manager is None:
        raise HTTPException(status_code=404, detail="Complex manager not found.")
    warning = None
    if manager.is_active and not status_in.is_active and manager.facility_id:
        other_active_managers = db.query(User.id).filter(
            User.role == "complex_manager",
            User.is_active.is_(True),
            User.facility_id == manager.facility_id,
            User.id != manager.id,
        ).count()
        if other_active_managers == 0:
            warning = "This complex will have no active manager."
    if manager.is_active != status_in.is_active:
        manager.is_active = status_in.is_active
        manager.token_version += 1
        db.query(RefreshToken).filter(
            RefreshToken.user_id == manager.id,
            RefreshToken.revoked_at.is_(None),
        ).update({RefreshToken.revoked_at: utc_now()}, synchronize_session=False)
        add_audit_log(
            db,
            request,
            "manager_deactivate" if not manager.is_active else "manager_reactivate",
            "user",
            manager.id,
            super_admin.id,
        )
        db.commit()
        db.refresh(manager)
    return {
        **UserRead.model_validate(manager).model_dump(mode="json"),
        "warning": warning,
    }


@router.post("/managers/{manager_id}/reset-password")
def reset_manager_password(
    manager_id: uuid.UUID,
    db: Session = Depends(get_db),
    super_admin: User = Depends(get_current_super_admin),
    request: Request = None,
):
    manager = db.query(User).filter(
        User.id == manager_id,
        User.role == "complex_manager",
    ).first()
    if manager is None:
        raise HTTPException(status_code=404, detail="Complex manager not found.")
    temporary_password = _temporary_password()
    manager.hashed_password = get_password_hash(temporary_password)
    manager.must_change_password = True
    manager.token_version += 1
    db.query(RefreshToken).filter(
        RefreshToken.user_id == manager.id,
        RefreshToken.revoked_at.is_(None),
    ).update({RefreshToken.revoked_at: utc_now()}, synchronize_session=False)
    add_audit_log(
        db,
        request,
        "manager_password_reset",
        "user",
        manager.id,
        super_admin.id,
    )
    db.commit()
    return {"temporary_password": temporary_password, "must_change_password": True}


@router.get("/citizens")
def list_citizens(
    search: Optional[str] = Query(None, max_length=200),
    is_active: Optional[bool] = Query(None),
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
    _super_admin: User = Depends(get_current_super_admin),
):
    registration_count = func.count(Registration.id).label("registrations_count")
    query = db.query(User, registration_count).outerjoin(
        Registration, Registration.user_id == User.id
    ).filter(User.role == "citizen").group_by(User.id)
    if search:
        search_pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(User.full_name.ilike(search_pattern), User.email.ilike(search_pattern), User.phone.ilike(search_pattern))
        )
    if is_active is not None:
        query = query.filter(User.is_active.is_(is_active))
    total = query.count()
    rows = query.order_by(User.full_name.asc(), User.email.asc()).offset(offset).limit(limit).all()
    return {
        "items": [
            {
                **UserRead.model_validate(user).model_dump(mode="json"),
                "registrations_count": count,
            }
            for user, count in rows
        ],
        "total": total,
        "offset": offset,
        "limit": limit,
    }

@router.get("/users", response_model=List[UserRead])
def list_users(
    role: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    facility_id: Optional[uuid.UUID] = Query(None),
    complex_search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """Super Admin lists all users; complex managers list members at their complex."""
    if admin.role in COMPLEX_MANAGER_ROLES:
        if not admin.facility_id:
            return []
        query = db.query(User).join(Registration, Registration.user_id == User.id).filter(
            Registration.facility_id == admin.facility_id,
            Registration.status == "approved"
        ).distinct()
    else:
        query = db.query(User)

    if facility_id and admin.role in COMPLEX_MANAGER_ROLES:
        if facility_id != admin.facility_id:
            return []
    if facility_id:
        if role == "complex_manager":
            query = query.filter(User.facility_id == facility_id)
        elif role == "citizen":
            query = query.join(
                Registration, Registration.user_id == User.id
            ).filter(
                Registration.facility_id == facility_id,
                Registration.status == "approved"
            ).distinct()
        else:
            manager_facility_ids = db.query(User.id).filter(
                User.facility_id == facility_id,
                User.role == "complex_manager"
            )
            member_user_ids = db.query(Registration.user_id).filter(
                Registration.facility_id == facility_id,
                Registration.status == "approved"
            )
            query = query.filter(or_(User.id.in_(manager_facility_ids), User.id.in_(member_user_ids)))

    if complex_search and admin.role not in COMPLEX_MANAGER_ROLES:
        search_text = f"%{complex_search}%"
        matching_facility_ids = db.query(Facility.id).filter(Facility.name.ilike(search_text))
        approved_member_ids = db.query(Registration.user_id).join(
            Facility, Facility.id == Registration.facility_id
        ).filter(
            Facility.name.ilike(search_text),
            Registration.status == "approved"
        )
        query = query.filter(or_(
            User.facility_id.in_(matching_facility_ids),
            User.id.in_(approved_member_ids)
        ))
    if role:
        query = query.filter(User.role == role)
    if search:
        search_fmt = f"%{search}%"
        query = query.filter((User.email.ilike(search_fmt)) | (User.full_name.ilike(search_fmt)))
    return query.order_by(User.created_at.desc()).limit(100).all()

@router.patch("/users/{user_id}/active", response_model=UserRead)
def update_user_active_status(
    user_id: uuid.UUID,
    status_in: UserActiveUpdate,
    db: Session = Depends(get_db),
    super_admin: User = Depends(get_current_super_admin),
    request: Request = None,
):
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.id == super_admin.id and not status_in.is_active:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account.")
    if user.role == "super_admin" and user.is_active and not status_in.is_active:
        active_super_admins = db.query(User).filter(
            User.role == "super_admin",
            User.is_active.is_(True)
        ).count()
        if active_super_admins <= 1:
            raise HTTPException(status_code=409, detail="The last active super admin cannot be deactivated.")
    if user.is_active != status_in.is_active:
        user.is_active = status_in.is_active
        user.token_version += 1
        db.query(RefreshToken).filter(
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None)
        ).update(
            {RefreshToken.revoked_at: utc_now()},
            synchronize_session=False
        )
        add_audit_log(
            db, request, "user_deactivate" if not user.is_active else "user_reactivate",
            "user", user.id, super_admin.id
        )
        db.commit()
        db.refresh(user)
    return user


@router.get("/audit-logs")
def list_audit_logs(
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    action: Optional[str] = Query(None, max_length=80),
    actor_id: Optional[uuid.UUID] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    _super_admin: User = Depends(get_current_super_admin),
):
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action == action)
    if actor_id:
        query = query.filter(AuditLog.actor_id == actor_id)
    if date_from:
        query = query.filter(
            AuditLog.created_at >= datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        )
    if date_to:
        query = query.filter(
            AuditLog.created_at < datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=timezone.utc)
        )
    total = query.count()
    entries = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).offset(offset).limit(limit).all()
    referenced_user_ids = {
        entry.actor_id for entry in entries if entry.actor_id is not None
    } | {
        uuid.UUID(str(entry.metadata_json["user_id"]))
        for entry in entries
        if entry.metadata_json.get("user_id")
    }
    users = {
        user.id: user
        for user in db.query(User).filter(User.id.in_(referenced_user_ids)).all()
    } if referenced_user_ids else {}
    referenced_facility_ids = {
        uuid.UUID(str(entry.metadata_json["facility_id"]))
        for entry in entries
        if entry.metadata_json.get("facility_id")
    }
    facilities = {
        facility.id: facility.name
        for facility in db.query(Facility).filter(Facility.id.in_(referenced_facility_ids)).all()
    } if referenced_facility_ids else {}
    return {
        "items": [
            {
                **AuditLogRead.model_validate(entry).model_dump(mode="json"),
                "actor": (
                    {"full_name": users[entry.actor_id].full_name, "email": users[entry.actor_id].email}
                    if entry.actor_id in users
                    else None
                ),
                "member_name": (
                    users[uuid.UUID(str(entry.metadata_json["user_id"]))].full_name
                    or users[uuid.UUID(str(entry.metadata_json["user_id"]))].email
                    if entry.metadata_json.get("user_id")
                    and uuid.UUID(str(entry.metadata_json["user_id"])) in users
                    else None
                ),
                "facility_name": (
                    facilities.get(uuid.UUID(str(entry.metadata_json["facility_id"])))
                    if entry.metadata_json.get("facility_id")
                    else None
                ),
            }
            for entry in entries
        ],
        "total": total,
        "offset": offset,
        "limit": limit,
    }

@router.get("/reports")
def get_admin_reports(
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    facility_id: Optional[uuid.UUID] = Query(None),
    sport_id: Optional[uuid.UUID] = Query(None),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """
    Comprehensive dashboard reports:
    - Overview KPI cards (total citizens, total complexes, pending regs, today's attendance)
    - Per-facility attendance breakdown
    - Per-sport attendance breakdown
    - Registration status distribution
    - 7-day attendance trends
    """
    is_facility_admin = admin.role in COMPLEX_MANAGER_ROLES
    if is_facility_admin:
        facility_id = admin.facility_id
    if is_facility_admin and not facility_id:
        return {
            "kpis": {
                "total_citizens": 0, "total_facilities": 0, "total_sports": 0,
                "total_registrations": 0, "pending_registrations": 0,
                "approved_registrations": 0, "rejected_registrations": 0,
                "active_memberships": 0,
                "total_attendance": 0, "checkins_count": 0, "checkouts_count": 0
            },
            "facility_breakdown": [], "sport_breakdown": [],
            "attendance_trends": [],
            "income": {
                "total_income": 0,
                "paid_registrations": 0,
                "by_facility": [],
                "by_sport": []
            },
            "registration_status_distribution": []
        }

    if date_from and date_to and date_to < date_from:
        raise HTTPException(status_code=422, detail="End date must be on or after start date.")
    start_utc = (
        datetime.combine(date_from, time.min, tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc)
        if date_from else None
    )
    end_utc = (
        datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc)
        if date_to else None
    )

    facilities_query = db.query(Facility)
    registrations_query = db.query(Registration)
    attendance_query = db.query(Attendance)
    citizens_query = db.query(User).filter(User.role == "citizen")
    sports_query = db.query(Sport)

    if is_facility_admin:
        facilities_query = facilities_query.filter(Facility.id == facility_id)
        registrations_query = registrations_query.filter(Registration.facility_id == facility_id)
        attendance_query = attendance_query.filter(Attendance.facility_id == facility_id)
        citizens_query = citizens_query.join(
            Registration, Registration.user_id == User.id
        ).filter(Registration.facility_id == facility_id).distinct()
        sports_query = sports_query.filter(Sport.facility_id == facility_id)
    elif facility_id:
        facilities_query = facilities_query.filter(Facility.id == facility_id)
        registrations_query = registrations_query.filter(Registration.facility_id == facility_id)
        attendance_query = attendance_query.filter(Attendance.facility_id == facility_id)
        citizens_query = citizens_query.join(
            Registration, Registration.user_id == User.id
        ).filter(Registration.facility_id == facility_id).distinct()
        sports_query = sports_query.filter(Sport.facility_id == facility_id)

    if sport_id:
        registrations_query = registrations_query.filter(Registration.sport_id == sport_id)
        attendance_query = attendance_query.filter(Attendance.sport_id == sport_id)
        sports_query = sports_query.filter(Sport.id == sport_id)
        if not is_facility_admin and not facility_id:
            citizens_query = citizens_query.join(
                Registration, Registration.user_id == User.id
            ).filter(Registration.sport_id == sport_id).distinct()
    if start_utc:
        registrations_query = registrations_query.filter(Registration.created_at >= start_utc)
        attendance_query = attendance_query.filter(Attendance.timestamp >= start_utc)
    if end_utc:
        registrations_query = registrations_query.filter(Registration.created_at < end_utc)
        attendance_query = attendance_query.filter(Attendance.timestamp < end_utc)

    paid_query = db.query(Registration).filter(
        Registration.payment_status == "paid",
        Registration.status == "approved"
    )
    if is_facility_admin:
        paid_query = paid_query.filter(Registration.facility_id == facility_id)
    elif facility_id:
        paid_query = paid_query.filter(Registration.facility_id == facility_id)
    if sport_id:
        paid_query = paid_query.filter(Registration.sport_id == sport_id)
    if start_utc:
        paid_query = paid_query.filter(Registration.paid_at >= start_utc)
    if end_utc:
        paid_query = paid_query.filter(Registration.paid_at < end_utc)

    total_income = sum(
        float(reg.amount_paid or 0)
        for reg in paid_query.all()
    )
    paid_count = paid_query.count()

    income_by_facility = []
    for f in facilities_query.all():
        facility_paid = paid_query.filter(Registration.facility_id == f.id).all()
        income_by_facility.append({
            "id": str(f.id),
            "name": f.name,
            "paid_registrations": len(facility_paid),
            "income": sum(float(reg.amount_paid or 0) for reg in facility_paid)
        })

    income_by_sport = []
    for s in sports_query.all():
        sport_paid = paid_query.filter(Registration.sport_id == s.id).all()
        income_by_sport.append({
            "id": str(s.id),
            "name": s.name,
            "paid_registrations": len(sport_paid),
            "income": sum(float(reg.amount_paid or 0) for reg in sport_paid)
        })

    total_citizens = citizens_query.count()
    total_facilities = facilities_query.count()
    total_sports = sports_query.count()
    
    total_registrations = registrations_query.count()
    pending_registrations = registrations_query.filter(Registration.status == "pending").count()
    approved_registrations = registrations_query.filter(Registration.status == "approved").count()
    rejected_registrations = registrations_query.filter(Registration.status == "rejected").count()
    active_memberships_query = db.query(Registration).filter(
        Registration.status == "approved",
        Registration.payment_status == "paid",
        Registration.membership_expires_at > utc_now()
    )
    if is_facility_admin:
        active_memberships_query = active_memberships_query.filter(
            Registration.facility_id == facility_id
        )
    elif facility_id:
        active_memberships_query = active_memberships_query.filter(
            Registration.facility_id == facility_id
        )
    if sport_id:
        active_memberships_query = active_memberships_query.filter(
            Registration.sport_id == sport_id
        )
    active_memberships = active_memberships_query.count()

    total_attendance = attendance_query.count()
    checkins_count = attendance_query.filter(Attendance.type == "in").count()
    checkouts_count = attendance_query.filter(Attendance.type == "out").count()

    # Per-facility breakdown
    facility_stats = []
    facilities = facilities_query.all()
    for f in facilities:
        attendance_facility_query = db.query(Attendance).filter(Attendance.facility_id == f.id)
        if sport_id:
            attendance_facility_query = attendance_facility_query.filter(Attendance.sport_id == sport_id)
        if start_utc:
            attendance_facility_query = attendance_facility_query.filter(Attendance.timestamp >= start_utc)
        if end_utc:
            attendance_facility_query = attendance_facility_query.filter(Attendance.timestamp < end_utc)
        count = attendance_facility_query.count()
        regs = db.query(Registration.user_id).filter(
            Registration.facility_id == f.id,
            Registration.status == "approved",
            Registration.payment_status == "paid",
            Registration.membership_expires_at > utc_now()
        )
        if sport_id:
            regs = regs.filter(Registration.sport_id == sport_id)
        regs = regs.distinct().count()
        facility_stats.append({
            "id": str(f.id),
            "name": f.name,
            "attendances": count,
            "enrolled_members": regs,
            "capacity": f.capacity or 0
        })

    # Per-sport breakdown
    sport_stats = []
    sports = sports_query.all()
    for s in sports:
        sport_attendance_query = db.query(Attendance).filter(Attendance.sport_id == s.id)
        if start_utc:
            sport_attendance_query = sport_attendance_query.filter(Attendance.timestamp >= start_utc)
        if end_utc:
            sport_attendance_query = sport_attendance_query.filter(Attendance.timestamp < end_utc)
        count = sport_attendance_query.count()
        regs = db.query(Registration.user_id).filter(
            Registration.sport_id == s.id,
            Registration.status == "approved",
            Registration.payment_status == "paid",
            Registration.membership_expires_at > utc_now()
        ).distinct().count()
        sport_stats.append({
            "id": str(s.id),
            "name": s.name,
            "monthly_price": float(s.monthly_price) if s.monthly_price is not None else None,
            "attendances": count,
            "enrolled_members": regs
        })

    # Daily attendance trends follow the selected local-date range.
    trends = []
    today = utc_now().astimezone(SPORTS_TIMEZONE).date()
    trend_start = date_from or (today - timedelta(days=6))
    trend_end = date_to or today
    day = trend_start
    while day <= trend_end:
        day_start = datetime.combine(day, time.min, tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc)
        day_end = day_start + timedelta(days=1)
        
        in_count = db.query(Attendance).filter(
            Attendance.timestamp >= day_start,
            Attendance.timestamp < day_end,
            Attendance.type == "in"
        )
        if is_facility_admin:
            in_count = in_count.filter(Attendance.facility_id == facility_id)
        elif facility_id:
            in_count = in_count.filter(Attendance.facility_id == facility_id)
        if sport_id:
            in_count = in_count.filter(Attendance.sport_id == sport_id)
        in_count = in_count.count()

        out_count = db.query(Attendance).filter(
            Attendance.timestamp >= day_start,
            Attendance.timestamp < day_end,
            Attendance.type == "out"
        )
        if is_facility_admin:
            out_count = out_count.filter(Attendance.facility_id == facility_id)
        elif facility_id:
            out_count = out_count.filter(Attendance.facility_id == facility_id)
        if sport_id:
            out_count = out_count.filter(Attendance.sport_id == sport_id)
        out_count = out_count.count()

        trends.append({
            "date": day.strftime("%b %d"),
            "checkins": in_count,
            "checkouts": out_count,
            "total": in_count + out_count
        })
        day += timedelta(days=1)

    return {
        "kpis": {
            "total_citizens": total_citizens,
            "total_facilities": total_facilities,
            "total_sports": total_sports,
            "total_registrations": total_registrations,
            "pending_registrations": pending_registrations,
            "approved_registrations": approved_registrations,
            "rejected_registrations": rejected_registrations,
            "active_memberships": active_memberships,
            "total_attendance": total_attendance,
            "checkins_count": checkins_count,
            "checkouts_count": checkouts_count
        },
        "facility_breakdown": facility_stats,
        "sport_breakdown": sport_stats,
        "attendance_trends": trends,
        "income": {
            "total_income": total_income,
            "paid_registrations": paid_count,
            "by_facility": income_by_facility,
            "by_sport": income_by_sport
        },
        "registration_status_distribution": [
            {"name": "Approved", "value": approved_registrations, "color": "#10B981"},
            {"name": "Pending", "value": pending_registrations, "color": "#F59E0B"},
            {"name": "Rejected", "value": rejected_registrations, "color": "#EF4444"}
        ]
    }


@router.get("/overview")
def get_admin_overview(
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    facility_id: Optional[uuid.UUID] = Query(None),
    sport_id: Optional[uuid.UUID] = Query(None),
    db: Session = Depends(get_db),
    super_admin: User = Depends(get_current_super_admin),
):
    today = utc_now().astimezone(SPORTS_TIMEZONE).date()
    date_from = date_from or today.replace(day=1)
    date_to = date_to or today
    if date_to < date_from:
        raise HTTPException(status_code=422, detail="End date must be on or after start date.")

    start_utc = datetime.combine(date_from, time.min, tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc)
    end_utc = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc)
    facilities_query = db.query(Facility)
    if facility_id:
        facilities_query = facilities_query.filter(Facility.id == facility_id)
    if sport_id:
        facilities_query = facilities_query.join(Sport, Sport.facility_id == Facility.id).filter(Sport.id == sport_id)
    facilities = facilities_query.order_by(Facility.name.asc()).all()
    facility_by_id = {facility.id: facility for facility in facilities}
    facility_ids = set(facility_by_id)
    if not facility_ids:
        return {
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "kpis": {
                "active_members": 0,
                "income": 0,
                "attendance_percentage": 0,
                "pending_applications": 0,
                "new_members": 0,
                "renewals": 0,
                "low_attendance_members": 0,
            },
            "by_facility": [],
            "by_sport": [],
        }

    current_memberships = db.query(Registration.user_id).filter(
        Registration.facility_id.in_(facility_ids),
        Registration.status == "approved",
        Registration.payment_status == "paid",
        Registration.membership_expires_at > utc_now(),
    ).distinct()
    if sport_id:
        current_memberships = current_memberships.filter(Registration.sport_id == sport_id)
    active_members = current_memberships.count()

    paid_in_period = db.query(Registration).options(
        joinedload(Registration.sport),
        joinedload(Registration.facility),
    ).filter(
        Registration.facility_id.in_(facility_ids),
        Registration.status.in_(("approved", "suspended")),
        Registration.payment_status == "paid",
        Registration.paid_at >= start_utc,
        Registration.paid_at < end_utc,
    ).order_by(Registration.paid_at.asc()).all()
    if sport_id:
        paid_in_period = [registration for registration in paid_in_period if registration.sport_id == sport_id]

    prior_memberships = db.query(Registration.user_id, Registration.sport_id).filter(
        Registration.facility_id.in_(facility_ids),
        Registration.status.in_(("approved", "suspended")),
        Registration.payment_status == "paid",
        Registration.paid_at < start_utc,
    ).all()
    if sport_id:
        prior_memberships = [
            row for row in prior_memberships if row.sport_id == sport_id
        ]
    seen_memberships = {(user_id, sport_id) for user_id, sport_id in prior_memberships}

    def new_stats():
        return {
            "income": 0.0,
            "new_members": 0,
            "renewals": 0,
            "present": 0,
            "scheduled": 0,
            "low_member_ids": set(),
        }

    facility_stats = {facility_id: new_stats() for facility_id in facility_ids}
    sport_stats = {}
    income = 0.0
    new_members = 0
    renewals = 0
    for registration in paid_in_period:
        facility_stat = facility_stats[registration.facility_id]
        sport_stat = sport_stats.setdefault(registration.sport_id, new_stats())
        amount = float(registration.amount_paid or 0)
        income += amount
        facility_stat["income"] += amount
        sport_stat["income"] += amount

        member_key = (registration.user_id, registration.sport_id)
        if member_key in seen_memberships:
            facility_stat["renewals"] += 1
            sport_stat["renewals"] += 1
            renewals += 1
        else:
            facility_stat["new_members"] += 1
            sport_stat["new_members"] += 1
            new_members += 1
            seen_memberships.add(member_key)

    attendance_registrations = db.query(Registration).filter(
        Registration.facility_id.in_(facility_ids),
        Registration.status.in_(("approved", "suspended")),
        Registration.payment_status == "paid",
        Registration.paid_at < end_utc,
        Registration.membership_expires_at >= start_utc,
    ).all()
    if sport_id:
        attendance_registrations = [
            registration for registration in attendance_registrations
            if registration.sport_id == sport_id
        ]
    present_total = 0
    scheduled_total = 0
    low_member_ids = set()
    low_sport_member_ids = {}
    months = []
    year, month = date_from.year, date_from.month
    while (year, month) <= (date_to.year, date_to.month):
        months.append(f"{year:04d}-{month:02d}")
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1

    for registration in attendance_registrations:
        member_present = 0
        member_scheduled = 0
        for month_value in months:
            calendar_data = compute_monthly_attendance(db, registration, month_str=month_value)
            for day in calendar_data.days:
                if date_from <= day.date <= date_to and day.status in {"present", "absent"}:
                    member_scheduled += 1
                    if day.status == "present":
                        member_present += 1
        present_total += member_present
        scheduled_total += member_scheduled
        facility_stat = facility_stats[registration.facility_id]
        sport_stat = sport_stats.setdefault(registration.sport_id, new_stats())
        facility_stat["present"] += member_present
        facility_stat["scheduled"] += member_scheduled
        sport_stat["present"] += member_present
        sport_stat["scheduled"] += member_scheduled
        if member_scheduled and member_present / member_scheduled < 0.5:
            facility_stat["low_member_ids"].add(registration.user_id)
            low_member_ids.add((registration.facility_id, registration.user_id))
            sport_stat["low_member_ids"].add(registration.user_id)
            low_sport_member_ids.setdefault(registration.sport_id, set()).add(registration.user_id)

    pending_by_facility = dict(
        db.query(Registration.facility_id, func.count(Registration.id))
        .filter(
            Registration.facility_id.in_(facility_ids),
            Registration.status == "pending",
        )
        .filter(Registration.sport_id == sport_id if sport_id else True)
        .group_by(Registration.facility_id)
        .all()
    )
    overdue_by_facility = dict(
        db.query(Registration.facility_id, func.count(Registration.id))
        .filter(
            Registration.facility_id.in_(facility_ids),
            Registration.status == "pending",
            Registration.created_at < utc_now() - timedelta(days=3),
        )
        .filter(Registration.sport_id == sport_id if sport_id else True)
        .group_by(Registration.facility_id)
        .all()
    )
    manager_counts = dict(
        db.query(User.facility_id, func.count(User.id))
        .filter(
            User.facility_id.in_(facility_ids),
            User.role == "complex_manager",
            User.is_active.is_(True),
        )
        .group_by(User.facility_id)
        .all()
    )
    sports_query = db.query(Sport).filter(Sport.facility_id.in_(facility_ids))
    if sport_id:
        sports_query = sports_query.filter(Sport.id == sport_id)
    sports = sports_query.all()
    sports_by_facility = {}
    for sport in sports:
        sports_by_facility.setdefault(sport.facility_id, []).append(sport)

    def percentage(stats):
        return round(stats["present"] * 100 / stats["scheduled"], 1) if stats["scheduled"] else 0.0

    by_facility = []
    for facility in facilities:
        stats = facility_stats[facility.id]
        warnings = []
        if manager_counts.get(facility.id, 0) == 0:
            warnings.append("No manager assigned")
        if overdue_by_facility.get(facility.id, 0):
            warnings.append(f"{overdue_by_facility[facility.id]} pending application(s) older than 3 days")
        if any(sport.start_time is None or sport.end_time is None for sport in sports_by_facility.get(facility.id, [])):
            warnings.append("Sport has no schedule")
        members = db.query(Registration.user_id).filter(
            Registration.facility_id == facility.id,
            Registration.status == "approved",
            Registration.payment_status == "paid",
            Registration.membership_expires_at > utc_now(),
        )
        if sport_id:
            members = members.filter(Registration.sport_id == sport_id)
        members = members.distinct().count()
        by_facility.append({
            "id": str(facility.id),
            "name": facility.name,
            "members": members,
            "income": round(stats["income"], 2),
            "attendance_percentage": percentage(stats),
            "pending_applications": pending_by_facility.get(facility.id, 0),
            "manager_count": manager_counts.get(facility.id, 0),
            "new_members": stats["new_members"],
            "renewals": stats["renewals"],
            "low_attendance_members": len(stats["low_member_ids"]),
            "warnings": warnings,
        })

    by_sport = []
    for sport in sports:
        stats = sport_stats.get(sport.id, new_stats())
        by_sport.append({
            "id": str(sport.id),
            "name": sport.name,
            "facility_id": str(sport.facility_id),
            "facility_name": facility_by_id[sport.facility_id].name,
            "income": round(stats["income"], 2),
            "new_members": stats["new_members"],
            "renewals": stats["renewals"],
            "attendance_percentage": percentage(stats),
            "low_attendance_members": len(stats["low_member_ids"]),
        })

    pending_applications = sum(pending_by_facility.values())
    return {
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "kpis": {
            "active_members": active_members,
            "income": round(income, 2),
            "attendance_percentage": round(present_total * 100 / scheduled_total, 1) if scheduled_total else 0.0,
            "pending_applications": pending_applications,
            "new_members": new_members,
            "renewals": renewals,
            "low_attendance_members": len(low_member_ids),
        },
        "by_facility": by_facility,
        "by_sport": by_sport,
    }


@router.get("/members/{user_id}/detail")
def get_member_detail(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """Manager / Super Admin: Member profile and membership history."""
    member = db.query(User).filter(User.id == user_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found.")

    reg_query = db.query(Registration).options(
        joinedload(Registration.facility),
        joinedload(Registration.sport),
    ).filter(Registration.user_id == user_id)

    if admin.role in COMPLEX_MANAGER_ROLES:
        if not admin.facility_id:
            raise HTTPException(status_code=403, detail="No assigned complex found.")
        reg_query = reg_query.filter(Registration.facility_id == admin.facility_id)

    registrations = reg_query.order_by(Registration.created_at.desc()).all()
    if admin.role in COMPLEX_MANAGER_ROLES and not registrations:
        raise HTTPException(status_code=403, detail="This member has no registrations at your complex.")

    return {
        "user": UserRead.model_validate(member),
        "registrations": [RegistrationRead.model_validate(r) for r in registrations],
    }


@router.get("/members/{user_id}/monthly", response_model=MonthlyAttendanceResponse)
def get_member_monthly_attendance(
    user_id: uuid.UUID,
    registration_id: uuid.UUID = Query(...),
    month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """Manager / Super Admin: View member's monthly attendance calendar."""
    registration = (
        db.query(Registration)
        .options(joinedload(Registration.sport), joinedload(Registration.facility))
        .filter(
            Registration.id == registration_id,
            Registration.user_id == user_id,
        )
        .first()
    )
    if not registration:
        raise HTTPException(status_code=404, detail="Registration not found.")
    if admin.role in COMPLEX_MANAGER_ROLES and registration.facility_id != admin.facility_id:
        raise HTTPException(status_code=403, detail="You can only view members of your assigned complex.")
    try:
        return compute_monthly_attendance(db, registration, month_str=month)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/manager/fees")
def get_manager_complex_fees(
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """Complex Manager: Overall fees collected and per-sport breakdown for assigned complex."""
    if admin.role not in COMPLEX_MANAGER_ROLES or not admin.facility_id:
        raise HTTPException(status_code=403, detail="Only assigned complex managers can view complex fees.")

    today = utc_now().astimezone(SPORTS_TIMEZONE).date()
    date_from = date_from or today.replace(day=1)
    date_to = date_to or today
    if date_to < date_from:
        raise HTTPException(status_code=422, detail="End date must be on or after start date.")

    start_utc = datetime.combine(date_from, time.min, tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc)
    end_utc = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc)

    facility = db.query(Facility).filter(Facility.id == admin.facility_id).first()
    sports = db.query(Sport).filter(Sport.facility_id == admin.facility_id).order_by(Sport.name.asc()).all()
    paid_regs = (
        db.query(Registration)
        .filter(
            Registration.facility_id == admin.facility_id,
            Registration.payment_status == "paid",
            Registration.paid_at.isnot(None),
            Registration.paid_at >= start_utc,
            Registration.paid_at < end_utc,
        )
        .all()
    )

    by_sport_map = {
        s.id: {
            "sport_id": str(s.id),
            "sport_name": s.name,
            "monthly_price": float(s.monthly_price or 0),
            "paid_count": 0,
            "income": 0.0,
        }
        for s in sports
    }
    overall_income = 0.0
    for reg in paid_regs:
        amount = float(reg.amount_paid or 0)
        overall_income += amount
        if reg.sport_id in by_sport_map:
            by_sport_map[reg.sport_id]["paid_count"] += 1
            by_sport_map[reg.sport_id]["income"] = round(by_sport_map[reg.sport_id]["income"] + amount, 2)

    return {
        "facility_id": str(admin.facility_id),
        "facility_name": facility.name if facility else "Assigned Complex",
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "overall_income": round(overall_income, 2),
        "total_paid_registrations": len(paid_regs),
        "by_sport": list(by_sport_map.values()),
    }
