import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload
from app.core.db import get_db
from app.core.audit import add_audit_log
from app.core.memberships import utc_now
from app.models.facility import Facility
from app.models.holiday import FacilityHoliday
from app.models.sport import Sport
from app.models.registration import Registration
from app.models.attendance import Attendance
from app.schemas.facility import FacilityCreate, FacilityRead, FacilityUpdate, FacilityWithSports
from app.schemas.holiday import HolidayCreate, HolidayRead
from app.schemas.sport import SportCreate, SportRead, SportScheduleUpdate, SportUpdate
from app.api.deps import get_current_admin, get_current_super_admin, get_optional_user, COMPLEX_MANAGER_ROLES
from app.core.registration_files import remove_registration_letter_files
from app.models.user import User

router = APIRouter(prefix="/facilities", tags=["facilities"])

def _require_facility_management_access(current_user: User, facility_id: uuid.UUID) -> None:
    if current_user.role == "super_admin":
        return
    if current_user.role == "complex_manager" and current_user.facility_id == facility_id:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You can only manage sports and details for your assigned complex."
    )

@router.get("/holidays", response_model=List[HolidayRead])
def list_holidays(
    facility_id: Optional[uuid.UUID] = Query(None),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    """List global and complex-specific holidays."""
    query = db.query(FacilityHoliday).options(joinedload(FacilityHoliday.facility))
    if current_user is not None and current_user.role in COMPLEX_MANAGER_ROLES:
        if current_user.facility_id:
            query = query.filter(
                or_(
                    FacilityHoliday.facility_id.is_(None),
                    FacilityHoliday.facility_id == current_user.facility_id,
                )
            )
        else:
            query = query.filter(FacilityHoliday.facility_id.is_(None))
    elif facility_id is not None:
        query = query.filter(
            or_(
                FacilityHoliday.facility_id.is_(None),
                FacilityHoliday.facility_id == facility_id,
            )
        )
    holidays = query.order_by(FacilityHoliday.date.asc()).all()
    return [
        HolidayRead(
            id=h.id,
            date=h.date,
            reason=h.reason,
            facility_id=h.facility_id,
            facility_name=h.facility.name if h.facility else None,
            created_at=h.created_at,
        )
        for h in holidays
    ]


@router.post("/holidays", response_model=HolidayRead, status_code=status.HTTP_201_CREATED)
def create_holiday(
    holiday_in: HolidayCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin),
    request: Request = None,
):
    """Complex managers set holidays for their own complex; super admins can set global or per-complex holidays."""
    target_facility_id = holiday_in.facility_id
    if current_user.role in COMPLEX_MANAGER_ROLES:
        if not current_user.facility_id:
            raise HTTPException(status_code=403, detail="No assigned complex found for your account.")
        if target_facility_id is not None and target_facility_id != current_user.facility_id:
            raise HTTPException(status_code=403, detail="You can only manage holidays for your assigned complex.")
        target_facility_id = current_user.facility_id

    facility = None
    if target_facility_id is not None:
        facility = db.query(Facility).filter(Facility.id == target_facility_id).first()
        if not facility:
            raise HTTPException(status_code=404, detail="Facility not found")

    existing = db.query(FacilityHoliday).filter(
        FacilityHoliday.date == holiday_in.date,
        FacilityHoliday.facility_id == target_facility_id
        if target_facility_id is not None
        else FacilityHoliday.facility_id.is_(None),
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="A holiday already exists for this date and scope.")

    holiday = FacilityHoliday(
        date=holiday_in.date,
        reason=holiday_in.reason,
        facility_id=target_facility_id,
        created_by=current_user.id,
    )
    db.add(holiday)
    db.flush()
    add_audit_log(
        db, request, "holiday_create", "facility_holiday", holiday.id, current_user.id,
        {"date": str(holiday.date), "facility_id": target_facility_id, "reason": holiday.reason},
    )
    db.commit()
    db.refresh(holiday)
    return HolidayRead(
        id=holiday.id,
        date=holiday.date,
        reason=holiday.reason,
        facility_id=holiday.facility_id,
        facility_name=facility.name if facility else None,
        created_at=holiday.created_at,
    )


@router.delete("/holidays/{holiday_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_holiday(
    holiday_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin),
    request: Request = None,
):
    holiday = db.query(FacilityHoliday).filter(FacilityHoliday.id == holiday_id).first()
    if not holiday:
        raise HTTPException(status_code=404, detail="Holiday not found")
    if current_user.role in COMPLEX_MANAGER_ROLES:
        if holiday.facility_id is None or holiday.facility_id != current_user.facility_id:
            raise HTTPException(status_code=403, detail="You can only delete holidays for your assigned complex.")
    add_audit_log(
        db, request, "holiday_delete", "facility_holiday", holiday.id, current_user.id,
        {"date": str(holiday.date), "facility_id": holiday.facility_id},
    )
    db.delete(holiday)
    db.commit()
    return None


@router.get("/", response_model=List[FacilityWithSports])
def list_facilities(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user)
):
    """List complexes: super admins see all, facility admins see only their assigned complex."""
    query = db.query(Facility).options(joinedload(Facility.sports))
    if current_user is not None and current_user.role in COMPLEX_MANAGER_ROLES:
        if not current_user.facility_id:
            return []
        query = query.filter(Facility.id == current_user.facility_id)
    facilities = query.all()
    now = utc_now()
    occupied_rows = (
        db.query(Registration.sport_id, func.count(Registration.id))
        .filter(
            Registration.status == "approved",
            or_(
                Registration.payment_status == "unpaid",
                Registration.membership_expires_at > now,
            ),
        )
        .group_by(Registration.sport_id)
        .all()
    )
    occupied_map = {sport_id: count for sport_id, count in occupied_rows}
    for facility in facilities:
        for sport in facility.sports:
            count = occupied_map.get(sport.id, 0)
            sport.active_members_count = count
            sport.seats_left = max(0, sport.capacity - count) if sport.capacity is not None else None
    if current_user is not None and current_user.role == "super_admin":
        manager_names = {}
        for assigned_facility_id, full_name, email in db.query(
            User.facility_id, User.full_name, User.email
        ).filter(
            User.role == "complex_manager",
            User.is_active.is_(True),
            User.facility_id.in_([facility.id for facility in facilities]),
        ).all():
            manager_names.setdefault(assigned_facility_id, []).append(full_name or email)
        for facility in facilities:
            facility.manager_names = manager_names.get(facility.id, [])
    return facilities

@router.post("/", response_model=FacilityRead, status_code=status.HTTP_201_CREATED)
def create_facility(
    facility_in: FacilityCreate,
    db: Session = Depends(get_db),
    super_admin=Depends(get_current_super_admin),
    request: Request = None
):
    """Admin: Add a new government sports complex."""
    facility = Facility(
        name=facility_in.name,
        address=facility_in.address,
        contact_number=facility_in.contact_number,
        capacity=facility_in.capacity,
        description=facility_in.description
    )
    db.add(facility)
    db.flush()
    add_audit_log(
        db, request, "facility_create", "facility", facility.id, super_admin.id,
        {"name": facility.name}
    )
    db.commit()
    db.refresh(facility)
    return facility

@router.patch("/{facility_id}", response_model=FacilityRead)
def update_facility(
    facility_id: uuid.UUID,
    facility_in: FacilityUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin),
    request: Request = None
):
    """Update a complex: managers are limited to their assigned facility."""
    _require_facility_management_access(current_user, facility_id)

    facility = db.query(Facility).filter(Facility.id == facility_id).first()
    if not facility:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facility not found")

    for field, value in facility_in.model_dump(exclude_unset=True).items():
        setattr(facility, field, value)

    add_audit_log(
        db, request, "facility_update", "facility", facility.id, current_user.id,
        {"fields": list(facility_in.model_fields_set)}
    )
    db.commit()
    db.refresh(facility)
    return facility

@router.delete("/{facility_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_facility(
    facility_id: uuid.UUID,
    db: Session = Depends(get_db),
    super_admin: User = Depends(get_current_super_admin),
    request: Request = None
):
    facility = db.query(Facility).filter(Facility.id == facility_id).first()
    if not facility:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facility not found")
    active_memberships = db.query(Registration.id).filter(
        Registration.facility_id == facility_id,
        Registration.status == "approved",
        Registration.payment_status == "paid",
        Registration.membership_expires_at > utc_now(),
    ).count()
    if active_memberships:
        raise HTTPException(
            status_code=409,
            detail=f"This complex cannot be deleted while it has {active_memberships} active membership(s).",
        )

    sport_ids = [sport_id for (sport_id,) in db.query(Sport.id).filter(
        Sport.facility_id == facility_id
    ).all()]
    letter_paths = [
        path for (path,) in db.query(Registration.doctor_letter_path).filter(
            Registration.facility_id == facility_id
        ).all()
    ]

    try:
        add_audit_log(
            db, request, "facility_delete", "facility", facility.id, super_admin.id,
            {"name": facility.name}
        )
        db.query(Attendance).filter(Attendance.facility_id == facility_id).delete(synchronize_session=False)
        db.query(Registration).filter(Registration.facility_id == facility_id).delete(synchronize_session=False)
        if sport_ids:
            db.query(Sport).filter(Sport.id.in_(sport_ids)).delete(synchronize_session=False)
        db.query(User).filter(User.facility_id == facility_id).update(
            {User.facility_id: None},
            synchronize_session=False
        )
        db.query(Facility).filter(Facility.id == facility_id).delete(synchronize_session=False)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise
    remove_registration_letter_files(letter_paths)
    return None

@router.post("/{facility_id}/sports", response_model=SportRead, status_code=status.HTTP_201_CREATED)
def add_sport_to_facility(
    facility_id: uuid.UUID,
    sport_in: SportCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin),
    request: Request = None
):
    """Add a sport to a complex managed by the current user."""
    _require_facility_management_access(current_user, facility_id)
    facility = db.query(Facility).filter(Facility.id == facility_id).first()
    if not facility:
        raise HTTPException(status_code=404, detail="Facility not found")
    
    sport = Sport(
        facility_id=facility_id,
        name=sport_in.name,
        description=sport_in.description,
        monthly_price=sport_in.monthly_price,
        start_time=sport_in.start_time,
        end_time=sport_in.end_time,
        operating_days=sport_in.operating_days,
        capacity=sport_in.capacity,
    )
    db.add(sport)
    db.flush()
    add_audit_log(
        db, request, "sport_create", "sport", sport.id, current_user.id,
        {"facility_id": facility_id, "name": sport.name}
    )
    db.commit()
    db.refresh(sport)
    return sport

@router.patch("/{facility_id}/sports/{sport_id}", response_model=SportRead)
def update_sport(
    facility_id: uuid.UUID,
    sport_id: uuid.UUID,
    sport_in: SportUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin),
    request: Request = None
):
    """Update sport details within a managed complex."""
    _require_facility_management_access(current_user, facility_id)
    sport = db.query(Sport).filter(
        Sport.id == sport_id,
        Sport.facility_id == facility_id
    ).first()
    if not sport:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sport not found")

    for field, value in sport_in.model_dump(exclude_unset=True).items():
        setattr(sport, field, value)
    if sport.start_time is not None and sport.end_time is not None and sport.start_time >= sport.end_time:
        raise HTTPException(status_code=422, detail="Sport end time must be later than start time")

    add_audit_log(
        db, request, "sport_update", "sport", sport.id, current_user.id,
        {"fields": list(sport_in.model_fields_set)}
    )
    db.commit()
    db.refresh(sport)
    return sport

@router.delete("/{facility_id}/sports/{sport_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sport(
    facility_id: uuid.UUID,
    sport_id: uuid.UUID,
    db: Session = Depends(get_db),
    super_admin: User = Depends(get_current_super_admin),
    request: Request = None
):
    sport = db.query(Sport).filter(
        Sport.id == sport_id,
        Sport.facility_id == facility_id
    ).first()
    if not sport:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sport not found")

    letter_paths = [
        path for (path,) in db.query(Registration.doctor_letter_path).filter(
            Registration.sport_id == sport_id
        ).all()
    ]
    try:
        add_audit_log(
            db, request, "sport_delete", "sport", sport.id, super_admin.id,
            {"facility_id": facility_id, "name": sport.name}
        )
        db.query(Attendance).filter(Attendance.sport_id == sport_id).delete(synchronize_session=False)
        db.query(Registration).filter(Registration.sport_id == sport_id).delete(synchronize_session=False)
        db.query(Sport).filter(Sport.id == sport_id).delete(synchronize_session=False)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise
    remove_registration_letter_files(letter_paths)
    return None

@router.patch("/sports/{sport_id}/schedule", response_model=SportRead)
def update_sport_schedule(
    sport_id: uuid.UUID,
    schedule_in: SportScheduleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin),
    request: Request = None
):
    """Set a sport schedule within a managed complex."""
    sport = db.query(Sport).filter(Sport.id == sport_id).first()
    if not sport:
        raise HTTPException(status_code=404, detail="Sport not found")

    _require_facility_management_access(current_user, sport.facility_id)
    sport.start_time = schedule_in.start_time
    sport.end_time = schedule_in.end_time
    updated_fields = ["start_time", "end_time"]
    if schedule_in.operating_days is not None:
        sport.operating_days = schedule_in.operating_days
        updated_fields.append("operating_days")
    add_audit_log(
        db, request, "sport_update", "sport", sport.id, current_user.id,
        {"fields": updated_fields, "facility_id": sport.facility_id}
    )
    db.commit()
    db.refresh(sport)
    return sport
