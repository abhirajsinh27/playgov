import uuid
import json
from io import BytesIO
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, UploadFile, File, Form, status
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload
from app.core.db import get_db
from app.core.config import settings
from app.core.audit import add_audit_log
from app.core.registration_files import (
    read_registration_letter,
    remove_registration_letter_files,
    store_registration_letter,
)
from app.core.registration_access import (
    require_manager_registration_scope,
    require_registration_access,
)
from app.core.upload_validation import sanitize_doctor_letter, sanitize_face_image
from app.core.rate_limit import check_user_rate_limit
from app.core.memberships import (
    SPORTS_TIMEZONE,
    add_calendar_month,
    india_month,
    india_month_bounds_utc,
    utc_now,
)
from app.core.razorpay import (
    RazorpayConfigurationError,
    RazorpayServiceError,
    capture_payment,
    create_order,
    get_order,
    get_order_payments,
    get_payment,
    verify_checkout_signature,
    verify_webhook_signature,
)
from app.core.face_recognition import (
    FaceImageError,
    FaceModelError,
    encode_face_reference,
    face_reference_file,
)
from app.models.registration import Registration
from app.models.security import PaymentEvent
from app.models.facility import Facility
from app.models.holiday import FacilityHoliday
from app.models.sport import Sport
from app.models.user import User
from app.schemas.registration import (
    CitizenNoticeRead,
    RazorpayOrderRead,
    RazorpayPaymentVerification,
    ReceiptRead,
    RegistrationRead,
    RejectRegistrationRequest,
    SuspendRegistrationRequest,
)
from app.api.deps import get_current_user, get_current_admin, COMPLEX_MANAGER_ROLES

router = APIRouter(prefix="/registrations", tags=["registrations"])

MAX_FILE_SIZE = 2 * 1024 * 1024  # 2 MiB
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf"}
RAZORPAY_MIN_AMOUNT_PAISE = 100
RAZORPAY_MAX_AMOUNT_PAISE = 50_000_000
RAZORPAY_ORDER_TTL = timedelta(minutes=30)


def _price_to_paise(amount: Optional[Decimal]) -> int:
    if amount is None:
        raise HTTPException(status_code=400, detail="A sport price must be configured before payment.")
    try:
        price = Decimal(str(amount))
    except InvalidOperation as error:
        raise HTTPException(status_code=400, detail="The configured sport price is invalid.") from error
    if not price.is_finite() or price <= 0:
        raise HTTPException(status_code=400, detail="The configured sport price must be greater than zero.")
    amount_paise = int((price * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if not RAZORPAY_MIN_AMOUNT_PAISE <= amount_paise <= RAZORPAY_MAX_AMOUNT_PAISE:
        raise HTTPException(
            status_code=400,
            detail="The payment amount must be between ₹1 and ₹5,00,000."
        )
    return amount_paise


def _razorpay_order_expired(registration: Registration) -> bool:
    created_at = registration.razorpay_order_created_at
    if created_at is None:
        return True
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - created_at >= RAZORPAY_ORDER_TTL


def _registration_for_payment(
    registration_id: uuid.UUID,
    db: Session,
    current_user: User
) -> Registration:
    registration = db.query(Registration).options(
        joinedload(Registration.user),
        joinedload(Registration.facility),
        joinedload(Registration.sport)
    ).filter(
        Registration.id == registration_id,
        Registration.user_id == current_user.id
    ).first()
    if not registration:
        raise HTTPException(status_code=404, detail="Registration not found")
    if registration.status != "approved":
        raise HTTPException(status_code=400, detail="Payment is available only after admin approval.")
    return registration


def _ensure_not_suspended_registration(
    db: Session,
    user_id: uuid.UUID,
    facility_id: uuid.UUID,
    sport_id: uuid.UUID,
    admin_action: bool = False,
) -> None:
    suspended_membership = db.query(Registration).filter(
        Registration.user_id == user_id,
        Registration.facility_id == facility_id,
        Registration.sport_id == sport_id,
        Registration.status == "suspended",
    ).first()
    if suspended_membership:
        reason = suspended_membership.suspension_reason or "Contact your complex manager."
        detail = (
            f"The citizen's membership for this sport is suspended ({reason}). Reinstate it before re-applying."
            if admin_action
            else f"Your membership for this sport is suspended: {reason} Contact your complex manager to reinstate it."
        )
        raise HTTPException(
            status_code=403,
            detail=detail,
        )


def _validate_monthly_registration(
    db: Session,
    user_id: uuid.UUID,
    facility_id: uuid.UUID,
    sport_id: uuid.UUID,
    admin_action: bool = False
):
    _ensure_not_suspended_registration(
        db, user_id, facility_id, sport_id, admin_action=admin_action
    )

    now = datetime.now(timezone.utc)
    month = india_month(now)
    month_start, next_month_start = india_month_bounds_utc(month)
    same_month = db.query(Registration).filter(
        Registration.user_id == user_id,
        Registration.facility_id == facility_id,
        Registration.sport_id == sport_id,
        or_(
            Registration.registration_month == month,
            and_(
                Registration.registration_month.is_(None),
                Registration.created_at >= month_start,
                Registration.created_at < next_month_start
            )
        )
    ).first()
    if same_month:
        detail = (
            "The citizen already applied for this sport at this complex this month."
            if admin_action
            else "You can apply for this sport at this complex only once per calendar month."
        )
        raise HTTPException(
            status_code=409,
            detail=detail
        )

    active_membership = db.query(Registration).filter(
        Registration.user_id == user_id,
        Registration.facility_id == facility_id,
        Registration.sport_id == sport_id,
        Registration.status == "approved",
        Registration.payment_status == "paid",
        Registration.membership_expires_at > utc_now()
    ).first()
    if active_membership:
        detail = (
            "The citizen's monthly membership is still active."
            if admin_action
            else "Your monthly membership is still active. You can apply again after it expires."
        )
        raise HTTPException(
            status_code=409,
            detail=detail
        )
    return month


async def _read_doctor_letter(doctor_letter: UploadFile) -> tuple[str, bytes, str]:
    try:
        contents = await doctor_letter.read(MAX_FILE_SIZE + 1)
    finally:
        await doctor_letter.close()
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="Doctor's certificate must be 2 MiB or smaller.")
    try:
        extension, sanitized, content_type = sanitize_doctor_letter(
            doctor_letter.filename,
            contents,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if len(sanitized) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="The processed certificate exceeds the 2 MiB limit.")
    return extension, sanitized, content_type


def _is_monthly_registration_conflict(error: IntegrityError) -> bool:
    constraint_name = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
    error_message = str(error.orig).lower()
    return (
        constraint_name == "uq_registrations_user_facility_sport_month"
        or (
            "unique constraint failed" in error_message
            and "registrations.user_id" in error_message
            and "registrations.facility_id" in error_message
            and "registrations.sport_id" in error_message
            and "registrations.registration_month" in error_message
        )
    )


def _raise_payment_service_error(error: Exception) -> None:
    if isinstance(error, RazorpayConfigurationError):
        raise HTTPException(status_code=503, detail=str(error)) from error
    if isinstance(error, RazorpayServiceError):
        raise HTTPException(status_code=502, detail=str(error)) from error
    raise error


def _payment_order_response(
    registration: Registration,
    order: dict,
    amount_paise: int
) -> dict:
    key_id = settings.RAZORPAY_KEY_ID
    order_id = order.get("id")
    if not key_id or not order_id:
        raise HTTPException(status_code=502, detail="Razorpay returned an incomplete order.")
    return {
        "order_id": order_id,
        "amount": amount_paise,
        "currency": "INR",
        "key_id": key_id,
        "description": f"{registration.sport.name} at {registration.facility.name}"
    }


def _validate_payment_details(
    registration: Registration,
    order_id: str,
    payment: dict
) -> None:
    if registration.razorpay_order_id != order_id:
        raise HTTPException(status_code=400, detail="This payment order does not belong to this registration.")
    if registration.payment_amount is None:
        raise HTTPException(status_code=409, detail="The expected payment amount is missing.")
    expected_amount = _price_to_paise(registration.payment_amount)
    if payment.get("order_id") != order_id:
        raise HTTPException(status_code=400, detail="Razorpay payment is linked to a different order.")
    if payment.get("amount") != expected_amount or payment.get("currency") != "INR":
        raise HTTPException(status_code=400, detail="Razorpay payment amount does not match the order.")


def _validate_captured_payment(
    registration: Registration,
    order_id: str,
    payment: dict
) -> None:
    _validate_payment_details(registration, order_id, payment)
    if payment.get("status") != "captured":
        raise HTTPException(status_code=409, detail="Payment is not captured yet. Please try again shortly.")


def _generate_receipt_number(reg: Registration, paid_at: datetime) -> str:
    local_dt = paid_at.astimezone(SPORTS_TIMEZONE) if paid_at.tzinfo else paid_at.replace(tzinfo=timezone.utc).astimezone(SPORTS_TIMEZONE)
    short_id = str(reg.id).split("-")[0].upper()
    return f"PG-{local_dt.strftime('%Y%m%d')}-{short_id}"


def _sport_occupied_seats(db: Session, sport_id: uuid.UUID) -> int:
    now = utc_now()
    return (
        db.query(func.count(Registration.id))
        .filter(
            Registration.sport_id == sport_id,
            Registration.status == "approved",
            or_(
                Registration.payment_status == "unpaid",
                Registration.membership_expires_at > now,
            ),
        )
        .scalar()
        or 0
    )


def _lock_sport_for_capacity(db: Session, sport_id: uuid.UUID) -> Optional[Sport]:
    return db.query(Sport).filter(
        Sport.id == sport_id
    ).with_for_update().populate_existing().first()


def _record_captured_payment(
    registration: Registration,
    payment: dict,
    db: Session,
    request: Optional[Request] = None,
    commit: bool = True,
) -> Registration:
    locked_registration = db.query(Registration).filter(
        Registration.id == registration.id
    ).with_for_update().populate_existing().first()
    if not locked_registration:
        raise HTTPException(status_code=404, detail="Registration not found.")
    if locked_registration.payment_status == "paid":
        if locked_registration.payment_reference == payment.get("id"):
            return locked_registration
        raise HTTPException(status_code=409, detail="A different payment is already recorded for this registration.")

    _validate_captured_payment(
        locked_registration,
        payment.get("order_id", ""),
        payment,
    )
    locked_registration.payment_status = "paid"
    locked_registration.amount_paid = Decimal(payment["amount"]) / Decimal(100)
    locked_registration.paid_at = datetime.now(timezone.utc)
    locked_registration.membership_expires_at = add_calendar_month(locked_registration.paid_at)
    locked_registration.payment_reference = payment["id"]
    if not getattr(locked_registration, "receipt_number", None):
        locked_registration.receipt_number = _generate_receipt_number(
            locked_registration,
            locked_registration.paid_at,
        )
    add_audit_log(
        db, request, "payment_recorded", "registration", locked_registration.id,
        locked_registration.user_id,
        {"amount": str(locked_registration.amount_paid), "provider": "razorpay"}
    )
    if commit:
        db.commit()
        db.refresh(locked_registration)
    return locked_registration


def _existing_payment_event(db: Session, provider_event_id: str) -> Optional[PaymentEvent]:
    return db.query(PaymentEvent).filter(
        PaymentEvent.provider_event_id == provider_event_id
    ).first()


def _already_processed_event(event: PaymentEvent) -> dict:
    return {"status": "already processed", "result": event.result}


def _persist_payment_event(db: Session, event: PaymentEvent) -> dict:
    db.add(event)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = _existing_payment_event(db, event.provider_event_id)
        if existing:
            return _already_processed_event(existing)
        raise
    return {"status": event.result}

@router.get("/payment/mode")
def get_payment_mode(current_user: User = Depends(get_current_user)):
    """Tell the citizen UI which configured payment mode is active."""
    return {
        "mode": (
            "demo" if settings.DEMO_PAYMENTS_ENABLED
            else settings.PAYMENT_MODE or "unconfigured"
        )
    }


@router.post("/", response_model=RegistrationRead, status_code=status.HTTP_201_CREATED)
async def create_registration(
    facility_id: str = Form(...),
    sport_id: str = Form(...),
    doctor_letter: UploadFile = File(...),
    face_consent: bool = Form(False),
    face_photo: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None
):
    """
    Citizen registers for a sport at a sports complex with doctor's clearance letter.
    Validates file format and size (<= 2 MiB, JPEG/PNG/PDF).
    """
    try:
        facility_uuid = uuid.UUID(facility_id)
        sport_uuid = uuid.UUID(sport_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid facility or sport ID format")

    facility = db.query(Facility).filter(Facility.id == facility_uuid).first()
    if not facility:
        raise HTTPException(status_code=404, detail="Facility not found")

    sport = db.query(Sport).filter(Sport.id == sport_uuid, Sport.facility_id == facility_uuid).first()
    if not sport:
        raise HTTPException(status_code=404, detail="Sport not found at this facility")

    month = _validate_monthly_registration(
        db,
        current_user.id,
        facility_uuid,
        sport_uuid
    )
    ext, contents, content_type = await _read_doctor_letter(doctor_letter)

    face_reference = None
    if face_consent and face_photo is None:
        raise HTTPException(status_code=400, detail="Upload a face-only selfie to enroll face attendance.")
    if not face_consent and face_photo is not None:
        raise HTTPException(status_code=400, detail="Face photo upload requires explicit consent.")
    if face_photo is not None:
        try:
            face_contents = await face_photo.read(MAX_FILE_SIZE + 1)
        finally:
            await face_photo.close()
        if len(face_contents) > MAX_FILE_SIZE:
            raise HTTPException(status_code=400, detail="Face selfie must be 2 MiB or smaller.")
        try:
            _, face_contents = sanitize_face_image(face_photo.filename, face_contents)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        try:
            face_reference = encode_face_reference(face_contents)
        except FaceImageError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except FaceModelError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
    stored_letter_key = store_registration_letter(ext, contents, content_type)

    previous_face_reference = current_user.face_reference_path
    new_face_filename = None
    if face_reference is not None:
        settings.private_face_path.mkdir(parents=True, exist_ok=True)
        new_face_filename = f"{uuid.uuid4()}.bin"
        face_reference_file(new_face_filename).write_bytes(face_reference)
        current_user.face_reference_path = new_face_filename
        current_user.face_consent_at = datetime.now(timezone.utc)

    registration = Registration(
        user_id=current_user.id,
        facility_id=facility_uuid,
        sport_id=sport_uuid,
        doctor_letter_path=stored_letter_key,
        status="pending",
        payment_status="unpaid",
        registration_month=month
    )
    try:
        db.add(registration)
        db.flush()
        if new_face_filename:
            add_audit_log(
                db, request, "face_enrol", "user", current_user.id, current_user.id,
                {"registration_id": str(registration.id)}
            )
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if new_face_filename:
            face_reference_file(new_face_filename).unlink(missing_ok=True)
        remove_registration_letter_files([stored_letter_key])
        if not _is_monthly_registration_conflict(error):
            raise
        raise HTTPException(
            status_code=409,
            detail="You can apply for this sport at this complex only once per calendar month."
        ) from error
    except SQLAlchemyError:
        db.rollback()
        if new_face_filename:
            face_reference_file(new_face_filename).unlink(missing_ok=True)
        remove_registration_letter_files([stored_letter_key])
        raise
    if new_face_filename and previous_face_reference:
        face_reference_file(previous_face_reference).unlink(missing_ok=True)
    db.refresh(registration)

    # Eagerly load relationships for response
    reg_loaded = db.query(Registration).options(
        joinedload(Registration.user),
        joinedload(Registration.facility),
        joinedload(Registration.sport)
    ).filter(Registration.id == registration.id).first()

    return reg_loaded


@router.post("/admin", response_model=RegistrationRead, status_code=status.HTTP_201_CREATED)
async def create_admin_registration(
    user_id: uuid.UUID = Form(...),
    facility_id: uuid.UUID = Form(...),
    sport_id: uuid.UUID = Form(...),
    doctor_letter: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """Super admin: create a citizen application that still requires review and payment."""
    if admin.role != "super_admin":
        raise HTTPException(status_code=403, detail="Only super admins can create registrations for citizens.")

    citizen = db.query(User).filter(
        User.id == user_id,
        User.role == "citizen",
        User.is_active.is_(True)
    ).first()
    if not citizen:
        raise HTTPException(status_code=404, detail="Active citizen account not found.")
    facility = db.query(Facility).filter(Facility.id == facility_id).first()
    if not facility:
        raise HTTPException(status_code=404, detail="Complex not found.")
    sport = db.query(Sport).filter(
        Sport.id == sport_id,
        Sport.facility_id == facility_id
    ).first()
    if not sport:
        raise HTTPException(status_code=404, detail="Sport not found at this complex.")

    month = _validate_monthly_registration(
        db,
        citizen.id,
        facility_id,
        sport_id,
        admin_action=True
    )
    extension, contents, content_type = await _read_doctor_letter(doctor_letter)
    stored_letter_key = store_registration_letter(extension, contents, content_type)
    registration = Registration(
        user_id=citizen.id,
        facility_id=facility_id,
        sport_id=sport_id,
        doctor_letter_path=stored_letter_key,
        status="pending",
        payment_status="unpaid",
        registration_month=month
    )
    db.add(registration)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        remove_registration_letter_files([stored_letter_key])
        if _is_monthly_registration_conflict(error):
            raise HTTPException(
                status_code=409,
                detail="The citizen already applied for this sport at this complex this month."
            ) from error
        raise
    except SQLAlchemyError:
        db.rollback()
        remove_registration_letter_files([stored_letter_key])
        raise
    db.refresh(registration)
    return db.query(Registration).options(
        joinedload(Registration.user),
        joinedload(Registration.facility),
        joinedload(Registration.sport)
    ).filter(Registration.id == registration.id).first()


@router.get("/all", response_model=List[RegistrationRead])
def list_all_registrations(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """View registrations for the admin's assigned complex; super admin sees all."""
    query = db.query(Registration).options(
        joinedload(Registration.user),
        joinedload(Registration.facility),
        joinedload(Registration.sport)
    )
    if admin.role in COMPLEX_MANAGER_ROLES:
        if not admin.facility_id:
            return []
        query = query.filter(Registration.facility_id == admin.facility_id)
    regs = query.order_by(Registration.created_at.desc()).all()
    return regs

@router.delete("/{registration_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_registration(
    registration_id: uuid.UUID,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
    request: Request = None
):
    if admin.role != "super_admin":
        raise HTTPException(status_code=403, detail="Only super admins can delete registrations.")
    registration = db.query(Registration).filter(Registration.id == registration_id).first()
    if not registration:
        raise HTTPException(status_code=404, detail="Registration not found.")
    letter_path = registration.doctor_letter_path
    add_audit_log(
        db, request, "registration_delete", "registration", registration.id,
        admin.id, {"user_id": registration.user_id}
    )
    db.delete(registration)
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise
    remove_registration_letter_files([letter_path])
    return None

@router.get("/my", response_model=List[RegistrationRead])
def list_my_registrations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Citizen: View all my registrations and statuses."""
    regs = db.query(Registration).options(
        joinedload(Registration.facility),
        joinedload(Registration.sport)
    ).filter(Registration.user_id == current_user.id).order_by(Registration.created_at.desc()).all()
    return regs


@router.get("/my/notices", response_model=List[CitizenNoticeRead])
def list_my_notices(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Citizen: In-app notices for approvals, rejections, payments, expiry, suspensions, and holidays."""
    now = utc_now()
    now_ist = now.astimezone(SPORTS_TIMEZONE).date()
    regs = (
        db.query(Registration)
        .options(joinedload(Registration.facility), joinedload(Registration.sport))
        .filter(Registration.user_id == current_user.id)
        .order_by(Registration.created_at.desc())
        .all()
    )
    notices: List[CitizenNoticeRead] = []
    active_facility_ids = set()

    for reg in regs:
        sport_name = reg.sport.name if reg.sport else "Sport"
        facility_name = reg.facility.name if reg.facility else "Complex"
        if reg.status == "approved" and reg.payment_status != "paid":
            notices.append(
                CitizenNoticeRead(
                    id=f"approved-{reg.id}",
                    type="approved",
                    title=f"Application approved: {sport_name}",
                    message=f"Your application for {sport_name} at {facility_name} is approved. Complete payment to activate your membership.",
                    registration_id=reg.id,
                    severity="info",
                )
            )
        elif reg.status == "rejected":
            notices.append(
                CitizenNoticeRead(
                    id=f"rejected-{reg.id}",
                    type="rejected",
                    title=f"Application rejected: {sport_name}",
                    message=f"Reason: {reg.rejection_reason or 'Please review and re-apply.'}",
                    registration_id=reg.id,
                    severity="danger",
                )
            )
        elif reg.status == "suspended":
            notices.append(
                CitizenNoticeRead(
                    id=f"suspended-{reg.id}",
                    type="suspended",
                    title=f"Membership suspended: {sport_name}",
                    message=f"Reason: {reg.suspension_reason or 'Suspended by complex manager.'} Fees are non-refundable.",
                    registration_id=reg.id,
                    severity="danger",
                )
            )
        elif reg.status == "approved" and reg.payment_status == "paid" and reg.membership_expires_at:
            expires_at = reg.membership_expires_at if reg.membership_expires_at.tzinfo else reg.membership_expires_at.replace(tzinfo=timezone.utc)
            if expires_at > now:
                active_facility_ids.add(reg.facility_id)
                days_left = max(0, (expires_at.astimezone(SPORTS_TIMEZONE).date() - now_ist).days)
                if days_left <= 7:
                    notices.append(
                        CitizenNoticeRead(
                            id=f"expiring-{reg.id}",
                            type="expiring_soon",
                            title=f"Membership ending in {days_left} day(s): {sport_name}",
                            message=f"Your {sport_name} membership at {facility_name} expires on {expires_at.astimezone(SPORTS_TIMEZONE).strftime('%d %b %Y')}. Renew in one click.",
                            registration_id=reg.id,
                            severity="warning",
                        )
                    )
            if reg.paid_at:
                paid_at = reg.paid_at if reg.paid_at.tzinfo else reg.paid_at.replace(tzinfo=timezone.utc)
                if (now - paid_at) <= timedelta(days=7):
                    notices.append(
                        CitizenNoticeRead(
                            id=f"paid-{reg.id}",
                            type="payment_done",
                            title=f"Payment received: {sport_name}",
                            message=f"Receipt {reg.receipt_number or ''} for {sport_name} at {facility_name} is ready.",
                            registration_id=reg.id,
                            severity="success",
                        )
                    )

    if active_facility_ids:
        upcoming_holidays = (
            db.query(FacilityHoliday)
            .filter(
                FacilityHoliday.date >= now_ist,
                FacilityHoliday.date <= now_ist + timedelta(days=7),
                or_(
                    FacilityHoliday.facility_id.is_(None),
                    FacilityHoliday.facility_id.in_(active_facility_ids),
                ),
            )
            .order_by(FacilityHoliday.date.asc())
            .all()
        )
        for holiday in upcoming_holidays:
            notices.append(
                CitizenNoticeRead(
                    id=f"holiday-{holiday.id}",
                    type="holiday",
                    title=f"Upcoming holiday on {holiday.date.strftime('%d %b %Y')}",
                    message=holiday.reason,
                    severity="info",
                )
            )

    return notices


def _get_registration_letter(
    registration_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    registration = db.query(Registration).filter(
        Registration.id == registration_id
    ).first()
    if registration is None or not registration.doctor_letter_path:
        raise HTTPException(status_code=404, detail="Doctor's certificate not found.")
    require_registration_access(
        current_user,
        registration,
        "You are not allowed to view this certificate.",
    )

    try:
        contents, media_type, extension = read_registration_letter(registration.doctor_letter_path)
    except (FileNotFoundError, ValueError):
        raise HTTPException(status_code=404, detail="Doctor's certificate not found.")
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=404, detail="Doctor's certificate not found.")
    return StreamingResponse(
        BytesIO(contents),
        media_type=media_type,
        headers={
            "Content-Disposition": f'inline; filename="letter{extension}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/{registration_id}/letter")
def get_registration_letter(
    registration_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _get_registration_letter(registration_id, db, current_user)


@router.get("/{registration_id}/doctor-letter.{extension}", include_in_schema=False)
def get_legacy_doctor_letter(
    registration_id: uuid.UUID,
    extension: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    response = _get_registration_letter(registration_id, db, current_user)
    if response.headers.get("content-type", "").split(";")[0] not in {
        "application/pdf",
        "image/jpeg",
        "image/png",
    }:
        raise HTTPException(status_code=404, detail="Doctor's certificate not found.")
    expected_type = {
        ".pdf": "application/pdf",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
    }.get(f".{extension.lower()}")
    if response.media_type != expected_type:
        raise HTTPException(status_code=404, detail="Doctor's certificate not found.")
    return response


@router.get("/manager/applications")
def list_manager_applications(
    db: Session = Depends(get_db),
    manager: User = Depends(get_current_admin),
):
    if manager.role != "complex_manager":
        raise HTTPException(status_code=403, detail="Only complex managers can view these applications.")
    if not manager.facility_id:
        raise HTTPException(
            status_code=403,
            detail="You are not assigned to a complex, contact head office.",
        )
    registrations = db.query(Registration).options(
        joinedload(Registration.user),
        joinedload(Registration.facility),
        joinedload(Registration.sport),
    ).filter(
        Registration.facility_id == manager.facility_id,
        or_(
            Registration.status == "pending",
            and_(
                Registration.status == "approved",
                Registration.payment_status == "unpaid",
            ),
        ),
    ).order_by(Registration.created_at.asc()).all()
    now = utc_now()
    pending = []
    awaiting_payment = []
    for registration in registrations:
        occupied = _sport_occupied_seats(db, registration.sport_id)
        capacity = registration.sport.capacity if registration.sport else None
        item = RegistrationRead.model_validate(registration).model_dump(mode="json")
        item["seats_left"] = max(0, capacity - occupied) if capacity is not None else None
        item["days_waiting"] = max(0, (now.date() - registration.created_at.date()).days)
        if registration.status == "pending":
            pending.append(item)
        else:
            awaiting_payment.append(item)
    return {"to_verify": pending, "approved_waiting_payment": awaiting_payment}


@router.get("/manager/members")
def list_manager_members(
    search: Optional[str] = Query(None, max_length=200),
    sport_id: Optional[uuid.UUID] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
    manager: User = Depends(get_current_admin),
):
    if manager.role != "complex_manager":
        raise HTTPException(status_code=403, detail="Only complex managers can view members.")
    if not manager.facility_id:
        raise HTTPException(
            status_code=403,
            detail="You are not assigned to a complex, contact head office.",
        )
    now = utc_now()
    query = db.query(Registration).options(
        joinedload(Registration.user),
        joinedload(Registration.facility),
        joinedload(Registration.sport),
    ).join(User, User.id == Registration.user_id).filter(
        Registration.facility_id == manager.facility_id,
        User.is_active.is_(True),
        or_(
            Registration.status == "suspended",
            and_(
                Registration.status == "approved",
                Registration.payment_status == "paid",
                Registration.membership_expires_at.isnot(None),
            ),
        ),
    )
    if search:
        search_pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(User.full_name.ilike(search_pattern), User.email.ilike(search_pattern))
        )
    if sport_id:
        query = query.filter(Registration.sport_id == sport_id)
    if status_filter == "suspended":
        query = query.filter(Registration.status == "suspended")
    elif status_filter == "active":
        query = query.filter(
            Registration.status == "approved",
            Registration.payment_status == "paid",
            Registration.membership_expires_at > now,
        )
    elif status_filter == "expiring":
        query = query.filter(
            Registration.status == "approved",
            Registration.payment_status == "paid",
            Registration.membership_expires_at > now,
            Registration.membership_expires_at <= now + timedelta(days=7),
        )
    elif status_filter == "expired":
        query = query.filter(
            Registration.status == "approved",
            Registration.payment_status == "paid",
            Registration.membership_expires_at <= now,
        )
    elif status_filter:
        raise HTTPException(status_code=422, detail="Status must be active, expiring, expired, or suspended.")

    total = query.count()
    members = query.order_by(Registration.created_at.desc()).offset(offset).limit(limit).all()
    return {
        "items": [RegistrationRead.model_validate(member).model_dump(mode="json") for member in members],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@router.patch("/{registration_id}/approve", response_model=RegistrationRead)
def approve_registration(
    registration_id: uuid.UUID,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
    request: Request = None
):
    """Admin: Approve doctor letter and registration."""
    reg = db.query(Registration).options(
        joinedload(Registration.user),
        joinedload(Registration.facility),
        joinedload(Registration.sport)
    ).filter(Registration.id == registration_id).first()
    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found")
    require_manager_registration_scope(admin, reg)

    if reg.status != "approved":
        sport = _lock_sport_for_capacity(db, reg.sport_id)
        if sport and sport.capacity is not None:
            locked_reg = db.query(Registration).filter(
                Registration.id == reg.id
            ).with_for_update().populate_existing().first()
            if not locked_reg:
                raise HTTPException(status_code=404, detail="Registration not found.")
            if (
                locked_reg.status != "approved"
                and _sport_occupied_seats(db, sport.id) >= sport.capacity
            ):
                raise HTTPException(status_code=409, detail="This sport has reached its seat capacity.")
            reg = locked_reg

    reg.status = "approved"
    reg.rejection_reason = None
    add_audit_log(
        db, request, "registration_approve", "registration", reg.id, admin.id,
        {"user_id": reg.user_id, "facility_id": reg.facility_id}
    )
    db.commit()
    db.refresh(reg)
    return reg

@router.patch("/{registration_id}/reject", response_model=RegistrationRead)
def reject_registration(
    registration_id: uuid.UUID,
    body: RejectRegistrationRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
    request: Request = None
):
    """Admin: Reject registration with a required reason."""
    reg = db.query(Registration).options(
        joinedload(Registration.user),
        joinedload(Registration.facility),
        joinedload(Registration.sport)
    ).filter(Registration.id == registration_id).first()
    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found")
    require_manager_registration_scope(admin, reg)

    reg.status = "rejected"
    reg.rejection_reason = body.reason
    add_audit_log(
        db, request, "registration_reject", "registration", reg.id, admin.id,
        {"user_id": reg.user_id, "facility_id": reg.facility_id, "reason": body.reason}
    )
    db.commit()
    db.refresh(reg)
    return reg


@router.post("/{registration_id}/reapply", response_model=RegistrationRead)
async def reapply_registration(
    registration_id: uuid.UUID,
    doctor_letter: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    """Citizen: Fix and re-apply for a rejected registration."""
    reg = db.query(Registration).options(
        joinedload(Registration.user),
        joinedload(Registration.facility),
        joinedload(Registration.sport),
    ).filter(
        Registration.id == registration_id,
        Registration.user_id == current_user.id,
    ).first()
    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found")
    if reg.status != "rejected":
        raise HTTPException(status_code=400, detail="Only rejected registrations can be re-applied.")
    _ensure_not_suspended_registration(
        db, current_user.id, reg.facility_id, reg.sport_id
    )

    old_letter_path = reg.doctor_letter_path
    new_letter_path = None
    if doctor_letter is not None:
        ext, contents, content_type = await _read_doctor_letter(doctor_letter)
        new_letter_path = store_registration_letter(contents, ext, content_type)
        reg.doctor_letter_path = new_letter_path
    elif not reg.doctor_letter_path:
        raise HTTPException(status_code=400, detail="A valid doctor's certificate is required.")

    reg.status = "pending"
    reg.rejection_reason = None
    add_audit_log(
        db, request, "registration_reapply", "registration", reg.id, current_user.id,
        {"facility_id": reg.facility_id, "sport_id": reg.sport_id},
    )
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        if new_letter_path:
            remove_registration_letter_files([new_letter_path])
        raise
    if new_letter_path and old_letter_path:
        remove_registration_letter_files([old_letter_path])
    db.refresh(reg)
    return reg


@router.get("/{registration_id}/receipt", response_model=ReceiptRead)
def get_registration_receipt(
    registration_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get printable payment receipt for citizen owner, assigned complex manager, or super admin."""
    reg = db.query(Registration).options(
        joinedload(Registration.user),
        joinedload(Registration.facility),
        joinedload(Registration.sport),
    ).filter(Registration.id == registration_id).first()
    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found")
    require_registration_access(
        current_user,
        reg,
        "You are not allowed to view this receipt.",
    )
    if reg.payment_status != "paid" or reg.paid_at is None or reg.membership_expires_at is None:
        raise HTTPException(status_code=400, detail="Receipt is available only after payment.")

    if not getattr(reg, "receipt_number", None):
        reg.receipt_number = _generate_receipt_number(reg, reg.paid_at)
        db.commit()
        db.refresh(reg)

    return ReceiptRead(
        receipt_number=reg.receipt_number,
        registration_id=reg.id,
        citizen_name=(reg.user.full_name if reg.user and reg.user.full_name else reg.user.email if reg.user else "Citizen"),
        citizen_email=reg.user.email if reg.user else "",
        complex_name=reg.facility.name if reg.facility else "Complex",
        sport_name=reg.sport.name if reg.sport else "Sport",
        amount_paid=float(reg.amount_paid or 0),
        paid_at=reg.paid_at,
        valid_from=reg.paid_at,
        valid_until=reg.membership_expires_at,
        payment_reference=reg.payment_reference,
    )


@router.post("/{registration_id}/renew", response_model=RegistrationRead, status_code=status.HTTP_201_CREATED)
async def renew_registration(
    registration_id: uuid.UUID,
    doctor_letter: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    """Citizen: One-click renewal reusing doctor certificate if under 180 days old."""
    prev = db.query(Registration).options(
        joinedload(Registration.sport),
        joinedload(Registration.facility),
    ).filter(
        Registration.id == registration_id,
        Registration.user_id == current_user.id,
    ).first()
    if not prev:
        raise HTTPException(status_code=404, detail="Registration not found")
    if prev.payment_status != "paid" or prev.paid_at is None:
        raise HTTPException(status_code=400, detail="Only paid memberships can be renewed.")
    if prev.status == "suspended":
        raise HTTPException(status_code=403, detail="Suspended memberships cannot be renewed.")
    _ensure_not_suspended_registration(
        db, current_user.id, prev.facility_id, prev.sport_id
    )

    sport = _lock_sport_for_capacity(db, prev.sport_id)
    if sport and sport.capacity is not None:
        if _sport_occupied_seats(db, sport.id) >= sport.capacity:
            raise HTTPException(status_code=409, detail="This sport has reached its seat capacity.")

    existing_open = db.query(Registration).filter(
        Registration.user_id == current_user.id,
        Registration.facility_id == prev.facility_id,
        Registration.sport_id == prev.sport_id,
        Registration.status.in_(["pending", "approved"]),
        Registration.payment_status == "unpaid",
    ).first()
    if existing_open:
        raise HTTPException(status_code=409, detail="You already have a pending or unpaid renewal for this sport.")

    now = utc_now()
    if doctor_letter is not None:
        ext, contents, content_type = await _read_doctor_letter(doctor_letter)
        letter_key = store_registration_letter(contents, ext, content_type)
        stored_new_file = True
    else:
        cert_date = prev.paid_at or prev.created_at
        if cert_date.tzinfo is None:
            cert_date = cert_date.replace(tzinfo=timezone.utc)
        if not prev.doctor_letter_path or (now - cert_date) >= timedelta(days=180):
            raise HTTPException(
                status_code=400,
                detail="Doctor's certificate is 180 days or older; please upload a new certificate.",
            )
        letter_key = prev.doctor_letter_path
        stored_new_file = False

    target_month = india_month(now)
    if prev.membership_expires_at is not None:
        exp = prev.membership_expires_at if prev.membership_expires_at.tzinfo else prev.membership_expires_at.replace(tzinfo=timezone.utc)
        if exp > now and india_month(exp) == target_month:
            target_month = india_month(add_calendar_month(exp))

    # Ensure unique registration_month doesn't collide with an expired record in the same month
    collision = db.query(Registration).filter(
        Registration.user_id == current_user.id,
        Registration.facility_id == prev.facility_id,
        Registration.sport_id == prev.sport_id,
        Registration.registration_month == target_month,
    ).first()
    if collision:
        target_month = india_month(add_calendar_month(datetime.combine(target_month, datetime.min.time(), tzinfo=timezone.utc)))

    renewed = Registration(
        user_id=current_user.id,
        facility_id=prev.facility_id,
        sport_id=prev.sport_id,
        doctor_letter_path=letter_key,
        status="pending",
        payment_status="unpaid",
        registration_month=target_month,
    )
    db.add(renewed)
    db.flush()
    add_audit_log(
        db, request, "registration_renew", "registration", renewed.id, current_user.id,
        {"previous_registration_id": prev.id, "reused_certificate": not stored_new_file},
    )
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        if stored_new_file:
            remove_registration_letter_files([letter_key])
        raise
    db.refresh(renewed)
    return renewed


@router.post("/{registration_id}/suspend", response_model=RegistrationRead)
def suspend_registration(
    registration_id: uuid.UUID,
    body: SuspendRegistrationRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
    request: Request = None,
):
    """Manager or Super Admin: Suspend a member with a required reason (no refunds)."""
    reg = db.query(Registration).options(
        joinedload(Registration.user),
        joinedload(Registration.facility),
        joinedload(Registration.sport),
    ).filter(Registration.id == registration_id).first()
    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found")
    require_manager_registration_scope(admin, reg)

    reg.status = "suspended"
    reg.suspended_at = utc_now()
    reg.suspension_reason = body.reason
    add_audit_log(
        db, request, "registration_suspend", "registration", reg.id, admin.id,
        {"user_id": reg.user_id, "facility_id": reg.facility_id, "reason": body.reason},
    )
    db.commit()
    db.refresh(reg)
    return reg


@router.post("/{registration_id}/reinstate", response_model=RegistrationRead)
def reinstate_registration(
    registration_id: uuid.UUID,
    body: SuspendRegistrationRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
    request: Request = None,
):
    reg = db.query(Registration).options(
        joinedload(Registration.user),
        joinedload(Registration.facility),
        joinedload(Registration.sport),
    ).filter(Registration.id == registration_id).first()
    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found.")
    require_manager_registration_scope(
        admin,
        reg,
        "You can only manage registrations for your assigned complex.",
    )
    if reg.status != "suspended":
        raise HTTPException(status_code=409, detail="Only a suspended membership can be reinstated.")
    reg.status = "approved"
    reg.suspended_at = None
    reg.suspension_reason = None
    add_audit_log(
        db,
        request,
        "registration_reinstate",
        "registration",
        reg.id,
        admin.id,
        {"user_id": reg.user_id, "facility_id": reg.facility_id, "reason": body.reason},
    )
    db.commit()
    db.refresh(reg)
    return reg


@router.post("/{registration_id}/payment/demo", response_model=RegistrationRead)
def simulate_registration_payment(
    registration_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None
):
    """Record a clearly marked local demo payment; disabled unless explicitly enabled."""
    if not settings.DEMO_PAYMENTS_ENABLED:
        raise HTTPException(
            status_code=403,
            detail="Demo payments are disabled. Configure DEMO_PAYMENTS_ENABLED only for local testing."
        )

    check_user_rate_limit(None, "payment", current_user.id, 10, 60)
    reg = _registration_for_payment(registration_id, db, current_user)
    if reg.payment_status == "paid":
        return reg
    if reg.razorpay_order_id:
        raise HTTPException(
            status_code=409,
            detail="A Razorpay order already exists for this registration; finish that payment instead."
        )

    amount_paise = _price_to_paise(reg.sport.monthly_price)
    amount = Decimal(amount_paise) / Decimal(100)
    reg.payment_status = "paid"
    reg.payment_amount = amount
    reg.amount_paid = amount
    reg.paid_at = datetime.now(timezone.utc)
    reg.membership_expires_at = add_calendar_month(reg.paid_at)
    reg.payment_reference = f"demo-{uuid.uuid4()}"
    if not getattr(reg, "receipt_number", None):
        reg.receipt_number = _generate_receipt_number(reg, reg.paid_at)
    add_audit_log(
        db, request, "payment_recorded", "registration", reg.id, current_user.id,
        {"amount": str(amount), "provider": "demo"}
    )
    db.commit()
    db.refresh(reg)
    return reg


@router.post("/{registration_id}/payment/order", response_model=RazorpayOrderRead)
def create_registration_payment_order(
    registration_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None
):
    """Create or reuse a server-owned Razorpay order for an approved registration."""
    check_user_rate_limit(None, "payment", current_user.id, 10, 60)
    reg = _registration_for_payment(registration_id, db, current_user)
    if reg.payment_status == "paid":
        raise HTTPException(status_code=409, detail="This registration has already been paid.")

    if reg.razorpay_order_id:
        if _razorpay_order_expired(reg):
            try:
                order = get_order(reg.razorpay_order_id)
            except (RazorpayConfigurationError, RazorpayServiceError) as error:
                _raise_payment_service_error(error)
            if order.get("status") == "paid":
                raise HTTPException(
                    status_code=409,
                    detail="Payment was received and is being confirmed. Refresh your registrations shortly."
                )
            reg.razorpay_order_id = None
            reg.razorpay_order_created_at = None
            reg.payment_amount = None
            db.flush()
        else:
            try:
                order = get_order(reg.razorpay_order_id)
            except (RazorpayConfigurationError, RazorpayServiceError) as error:
                _raise_payment_service_error(error)
            if (
                order.get("id") != reg.razorpay_order_id
                or order.get("receipt") != str(reg.id)
                or order.get("amount") != _price_to_paise(reg.payment_amount)
                or order.get("currency") != "INR"
            ):
                raise HTTPException(status_code=409, detail="The existing payment order needs manager review.")
            if order.get("status") == "paid":
                raise HTTPException(
                    status_code=409,
                    detail="Payment was received and is being confirmed. Refresh your registrations shortly."
                )
            if order.get("status") not in {"created", "attempted"}:
                raise HTTPException(status_code=409, detail="This payment order cannot be reused. Contact the complex manager.")
            return _payment_order_response(reg, order, int(order["amount"]))

    amount = reg.sport.monthly_price
    amount_paise = _price_to_paise(amount)
    amount_rupees = Decimal(amount_paise) / Decimal(100)
    try:
        order = create_order(
            amount_paise,
            str(reg.id),
            {
                "registration_id": str(reg.id),
                "user_id": str(reg.user_id),
                "facility_id": str(reg.facility_id),
            }
        )
    except (RazorpayConfigurationError, RazorpayServiceError) as error:
        _raise_payment_service_error(error)

    order_id = order.get("id")
    if (
        not isinstance(order_id, str)
        or not order_id
        or order.get("receipt") != str(reg.id)
        or order.get("amount") != amount_paise
        or order.get("currency") != "INR"
    ):
        raise HTTPException(status_code=502, detail="Razorpay returned an order that could not be verified.")
    reg.razorpay_order_id = order_id
    reg.razorpay_order_created_at = datetime.now(timezone.utc)
    reg.payment_amount = amount_rupees
    db.commit()
    db.refresh(reg)
    return _payment_order_response(reg, order, amount_paise)


@router.post("/{registration_id}/payment/verify", response_model=RegistrationRead)
def verify_registration_payment(
    registration_id: uuid.UUID,
    payment_in: RazorpayPaymentVerification,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None
):
    """Verify Checkout's signature and confirm the provider reports a captured payment."""
    check_user_rate_limit(None, "payment", current_user.id, 10, 60)
    reg = _registration_for_payment(registration_id, db, current_user)
    if reg.payment_status == "paid":
        if (
            reg.razorpay_order_id == payment_in.razorpay_order_id
            and reg.payment_reference == payment_in.razorpay_payment_id
        ):
            return reg
        raise HTTPException(status_code=409, detail="A different payment is already recorded.")
    if reg.razorpay_order_id != payment_in.razorpay_order_id:
        raise HTTPException(status_code=400, detail="This payment order does not belong to this registration.")

    try:
        signature_valid = verify_checkout_signature(
            payment_in.razorpay_order_id,
            payment_in.razorpay_payment_id,
            payment_in.razorpay_signature
        )
        if not signature_valid:
            raise HTTPException(status_code=400, detail="Razorpay payment signature is invalid.")
        payment = get_payment(payment_in.razorpay_payment_id)
        if payment.get("id") != payment_in.razorpay_payment_id:
            raise HTTPException(status_code=400, detail="Razorpay returned a different payment.")
        _validate_payment_details(reg, payment_in.razorpay_order_id, payment)
        if _razorpay_order_expired(reg) and payment.get("status") != "captured":
            raise HTTPException(
                status_code=409,
                detail="This Razorpay order expired after 30 minutes. Create a fresh payment order."
            )
        if payment.get("status") == "authorized":
            payment = capture_payment(
                payment_in.razorpay_payment_id,
                int(payment["amount"])
            )
        _validate_captured_payment(reg, payment_in.razorpay_order_id, payment)
    except (RazorpayConfigurationError, RazorpayServiceError) as error:
        _raise_payment_service_error(error)
    return _record_captured_payment(reg, payment, db, request)


@router.post("/payment/webhook", include_in_schema=False)
async def razorpay_payment_webhook(
    request: Request,
    x_razorpay_signature: Optional[str] = Header(None),
    x_razorpay_event_id: Optional[str] = Header(None, alias="x-razorpay-event-id"),
    db: Session = Depends(get_db)
):
    """Reconcile each signed Razorpay event at most once."""
    if not x_razorpay_signature:
        raise HTTPException(status_code=400, detail="Razorpay signature header is required.")
    if not x_razorpay_event_id or not x_razorpay_event_id.strip():
        raise HTTPException(status_code=400, detail="Razorpay event ID header is required.")
    provider_event_id = x_razorpay_event_id.strip()
    if len(provider_event_id) > 128:
        raise HTTPException(status_code=400, detail="Razorpay event ID is invalid.")
    body = await request.body()
    try:
        signature_valid = verify_webhook_signature(body, x_razorpay_signature)
    except RazorpayConfigurationError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    if not signature_valid:
        raise HTTPException(status_code=400, detail="Razorpay webhook signature is invalid.")

    try:
        event = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise HTTPException(status_code=400, detail="Razorpay webhook body is invalid.") from error
    if not isinstance(event, dict):
        raise HTTPException(status_code=400, detail="Razorpay webhook body is invalid.")
    event_type = event.get("event")
    if not isinstance(event_type, str) or not event_type:
        raise HTTPException(status_code=400, detail="Razorpay event type is missing.")
    existing_event = _existing_payment_event(db, provider_event_id)
    if existing_event:
        return _already_processed_event(existing_event)

    event_payload = event.get("payload")
    if event_type == "order.paid":
        order_payload = event_payload.get("order") if isinstance(event_payload, dict) else None
        order = order_payload.get("entity") if isinstance(order_payload, dict) else None
        if not isinstance(order, dict) or not order.get("id"):
            raise HTTPException(status_code=400, detail="Paid order details are missing.")
        order_id = order["id"]
    elif event_type in {"payment.captured", "payment.failed"}:
        payment_payload = event_payload.get("payment") if isinstance(event_payload, dict) else None
        payment = payment_payload.get("entity") if isinstance(payment_payload, dict) else None
        if not isinstance(payment, dict) or not payment.get("order_id") or not payment.get("id"):
            raise HTTPException(status_code=400, detail="Payment details are missing.")
        order_id = payment["order_id"]
    else:
        return _persist_payment_event(
            db,
            PaymentEvent(
                provider_event_id=provider_event_id,
                event_type=event_type,
                result="ignored",
            ),
        )

    registration = db.query(Registration).filter(
        Registration.razorpay_order_id == order_id
    ).with_for_update().first()
    if not registration:
        raise HTTPException(status_code=404, detail="Registration for this Razorpay order was not found.")
    existing_event = _existing_payment_event(db, provider_event_id)
    if existing_event:
        return _already_processed_event(existing_event)
    if registration.status != "approved":
        raise HTTPException(status_code=409, detail="Payment cannot be recorded for this registration.")

    if event_type == "payment.failed":
        result = "failed" if registration.payment_status != "paid" else "ignored_paid"
        return _persist_payment_event(
            db,
            PaymentEvent(
                provider_event_id=provider_event_id,
                event_type=event_type,
                registration_id=registration.id,
                result=result,
            ),
        )

    if event_type == "order.paid":
        if order.get("status") != "paid":
            raise HTTPException(status_code=409, detail="Razorpay order is not marked paid.")
        try:
            order_payments = get_order_payments(order_id)
        except (RazorpayConfigurationError, RazorpayServiceError) as error:
            _raise_payment_service_error(error)
        items = order_payments.get("items")
        captured_payments = [
            item for item in items
            if isinstance(item, dict)
            and item.get("order_id") == order_id
            and item.get("status") == "captured"
            and item.get("id")
        ] if isinstance(items, list) else []
        if not captured_payments:
            raise HTTPException(status_code=409, detail="No captured payment was found for this paid order.")
        payment = max(captured_payments, key=lambda item: item.get("created_at", 0))

    _validate_captured_payment(registration, order_id, payment)
    previously_paid = registration.payment_status == "paid"
    _record_captured_payment(registration, payment, db, request, commit=False)
    event_result = "already_paid" if previously_paid else "captured"
    return _persist_payment_event(
        db,
        PaymentEvent(
            provider_event_id=provider_event_id,
            event_type=event_type,
            registration_id=registration.id,
            result=event_result,
        ),
    )
