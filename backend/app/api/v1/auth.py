import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlsplit

import bcrypt
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.audit import add_audit_log
from app.core.config import settings
from app.core.db import get_db
from app.core.face_recognition import face_reference_file
from app.core.rate_limit import (
    check_ip_rate_limit,
    check_login_lockout,
    check_rate_limit,
    clear_login_failures,
    record_login_failure,
)
from app.core.registration_files import remove_registration_letter_files
from app.core.security import create_access_token, get_password_hash, verify_password
from app.models.attendance import Attendance
from app.models.registration import Registration
from app.models.security import AuditLog, RefreshToken
from app.models.user import User
from app.schemas.auth import (
    PasswordChange,
    SetPassword,
    Token,
    UserCreate,
    UserLogin,
    UserProfileUpdate,
    UserRead,
)

router = APIRouter(prefix="/auth", tags=["auth"])
REFRESH_COOKIE_NAME = "playgov_refresh"
REFRESH_ABSOLUTE_DAYS = 30
_DUMMY_PASSWORD_HASH = bcrypt.hashpw(
    hashlib.sha256(b"playgov-dummy-password").digest(),
    bcrypt.gensalt(rounds=12),
).decode("ascii")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _request_ip(request: Request) -> Optional[str]:
    return request.client.host if request.client else None


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def _set_refresh_cookie(response: Response, token: str, max_age: int) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        domain=settings.COOKIE_DOMAIN,
        path="/api/v1/auth",
        max_age=max(0, max_age),
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        domain=settings.COOKIE_DOMAIN,
        path="/api/v1/auth",
        secure=settings.COOKIE_SECURE,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
    )


def _create_refresh_token(
    db: Session,
    user: User,
    request: Request,
    family_id: Optional[uuid.UUID] = None,
    family_expires_at: Optional[datetime] = None,
) -> tuple[str, RefreshToken]:
    now = _utcnow()
    token = secrets.token_urlsafe(32)
    absolute_expiry = family_expires_at or (now + timedelta(days=REFRESH_ABSOLUTE_DAYS))
    expiry = min(now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS), absolute_expiry)
    row = RefreshToken(
        user_id=user.id,
        family_id=family_id or uuid.uuid4(),
        token_hash=_token_hash(token),
        expires_at=expiry,
        family_expires_at=absolute_expiry,
        created_at=now,
        user_agent=request.headers.get("user-agent", "")[:512] or None,
        ip=_request_ip(request),
    )
    db.add(row)
    return token, row


def _token_response(user: User) -> dict:
    return {
        "access_token": create_access_token(str(user.id), user.token_version),
        "token_type": "bearer",
        "user": user,
    }


def _csrf_guard(
    x_requested_with: Optional[str] = Header(None, alias="X-Requested-With"),
    origin: Optional[str] = Header(None, alias="Origin"),
    referer: Optional[str] = Header(None, alias="Referer"),
) -> None:
    if x_requested_with != "playgov":
        raise HTTPException(status_code=403, detail="Invalid request origin.")

    def normalized_origin(value: str, origin_header: bool = False) -> Optional[str]:
        try:
            parsed = urlsplit(value)
            port = parsed.port
        except ValueError:
            return None
        if (
            parsed.scheme.lower() not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or (origin_header and (parsed.path or parsed.query or parsed.fragment))
        ):
            return None
        host = parsed.hostname.lower()
        if ":" in host:
            host = f"[{host}]"
        authority = f"{host}:{port}" if port is not None else host
        return f"{parsed.scheme.lower()}://{authority}"

    configured_origins = settings.CORS_ORIGINS
    if isinstance(configured_origins, str):
        configured_origins = [item.strip() for item in configured_origins.split(",") if item.strip()]
    allowed_origins = {
        normalized
        for value in configured_origins
        if (normalized := normalized_origin(value, origin_header=True)) is not None
    }
    for value, is_origin_header in ((origin, True), (referer, False)):
        if value is None:
            continue
        request_origin = normalized_origin(value, origin_header=is_origin_header)
        if request_origin not in allowed_origins:
            raise HTTPException(status_code=403, detail="Invalid request origin.")


def _unauthorized_refresh() -> HTTPException:
    return HTTPException(status_code=401, detail="Refresh session is invalid or expired.")


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(
    user_in: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    check_ip_rate_limit(request, "register", 5, 60 * 60)
    email = str(user_in.email).strip().lower()
    existing_user = db.query(User).filter(User.email.ilike(email)).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="A user with this email already exists.")

    user = User(
        email=email,
        hashed_password=get_password_hash(user_in.password),
        full_name=user_in.full_name,
        role="citizen",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=Token)
def login(
    login_data: UserLogin,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    email = str(login_data.email).strip().lower()
    email_digest = hashlib.sha256(email.encode("utf-8")).hexdigest()
    ip = _request_ip(request) or "unknown"
    check_rate_limit(f"login:ip:{ip}:email:{email_digest}", 5, 60)
    check_login_lockout(email)

    user = db.query(User).filter(User.email.ilike(email)).first()
    password_valid = verify_password(login_data.password, user.hashed_password) if user else False
    if user is None:
        verify_password(login_data.password, _DUMMY_PASSWORD_HASH)
    if not password_valid or user is None or not user.is_active:
        record_login_failure(email)
        add_audit_log(
            db,
            request,
            action="login_failure",
            target_type="user",
            target_id=user.id if user else None,
            actor_id=None,
            metadata={"email_hash": email_digest},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    clear_login_failures(email)
    refresh_token, _ = _create_refresh_token(db, user, request)
    add_audit_log(
        db,
        request,
        action="login_success",
        target_type="user",
        target_id=user.id,
        actor_id=user.id,
    )
    db.commit()
    db.refresh(user)
    _set_refresh_cookie(
        response,
        refresh_token,
        settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
    )
    return _token_response(user)


@router.post("/refresh", response_model=Token)
def refresh(
    request: Request,
    response: Response,
    _csrf: None = Depends(_csrf_guard),
    db: Session = Depends(get_db),
):
    check_ip_rate_limit(request, "refresh", 30, 60)
    presented_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not presented_token:
        raise _unauthorized_refresh()
    stored = db.query(RefreshToken).filter(
        RefreshToken.token_hash == _token_hash(presented_token)
    ).with_for_update().first()
    if stored is None:
        raise _unauthorized_refresh()

    now = _utcnow()
    if stored.revoked_at is not None:
        db.query(RefreshToken).filter(
            RefreshToken.family_id == stored.family_id,
            RefreshToken.revoked_at.is_(None),
        ).update({RefreshToken.revoked_at: now}, synchronize_session=False)
        add_audit_log(
            db,
            request,
            action="refresh_reuse_detected",
            target_type="refresh_token_family",
            target_id=stored.family_id,
            actor_id=stored.user_id,
        )
        db.commit()
        raise _unauthorized_refresh()
    if stored.expires_at <= now or stored.family_expires_at <= now:
        db.query(RefreshToken).filter(
            RefreshToken.family_id == stored.family_id,
            RefreshToken.revoked_at.is_(None),
        ).update({RefreshToken.revoked_at: now}, synchronize_session=False)
        db.commit()
        raise _unauthorized_refresh()

    user = db.query(User).filter(User.id == stored.user_id).first()
    if user is None or not user.is_active:
        stored.revoked_at = now
        db.commit()
        raise _unauthorized_refresh()

    new_token, replacement = _create_refresh_token(
        db,
        user,
        request,
        family_id=stored.family_id,
        family_expires_at=stored.family_expires_at,
    )
    db.flush()
    stored.revoked_at = now
    stored.replaced_by = replacement.id
    db.commit()
    _set_refresh_cookie(
        response,
        new_token,
        int((replacement.expires_at - now).total_seconds()),
    )
    return _token_response(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    _csrf: None = Depends(_csrf_guard),
    db: Session = Depends(get_db),
):
    token = request.cookies.get(REFRESH_COOKIE_NAME)
    row = None
    if token:
        row = db.query(RefreshToken).filter(RefreshToken.token_hash == _token_hash(token)).first()
        if row and row.revoked_at is None:
            row.revoked_at = _utcnow()
    add_audit_log(
        db,
        request,
        action="logout",
        target_type="user",
        target_id=row.user_id if row else None,
        actor_id=row.user_id if row else None,
    )
    db.commit()
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = _utcnow()
    db.query(RefreshToken).filter(
        RefreshToken.user_id == current_user.id,
        RefreshToken.revoked_at.is_(None),
    ).update({RefreshToken.revoked_at: now}, synchronize_session=False)
    current_user.token_version += 1
    add_audit_log(
        db,
        request,
        action="logout_all",
        target_type="user",
        target_id=current_user.id,
        actor_id=current_user.id,
    )
    db.commit()
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    password_change: PasswordChange,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(password_change.current_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    current_user.hashed_password = get_password_hash(password_change.new_password)
    current_user.token_version += 1
    now = _utcnow()
    db.query(RefreshToken).filter(
        RefreshToken.user_id == current_user.id,
        RefreshToken.revoked_at.is_(None),
    ).update({RefreshToken.revoked_at: now}, synchronize_session=False)
    add_audit_log(
        db,
        request,
        action="password_change",
        target_type="user",
        target_id=current_user.id,
        actor_id=current_user.id,
    )
    db.commit()
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/set-password", response_model=Token)
def set_temporary_password(
    password_change: SetPassword,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user.must_change_password:
        raise HTTPException(status_code=409, detail="A temporary password is not awaiting replacement.")
    current_user.hashed_password = get_password_hash(password_change.new_password)
    current_user.must_change_password = False
    current_user.token_version += 1
    now = _utcnow()
    db.query(RefreshToken).filter(
        RefreshToken.user_id == current_user.id,
        RefreshToken.revoked_at.is_(None),
    ).update({RefreshToken.revoked_at: now}, synchronize_session=False)
    new_refresh_token, refresh_row = _create_refresh_token(db, current_user, request)
    add_audit_log(
        db,
        request,
        action="temporary_password_changed",
        target_type="user",
        target_id=current_user.id,
        actor_id=current_user.id,
    )
    db.commit()
    db.refresh(current_user)
    _set_refresh_cookie(
        response,
        new_refresh_token,
        int((refresh_row.expires_at - now).total_seconds()),
    )
    return _token_response(current_user)


@router.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.patch("/me", response_model=UserRead)
def update_me(
    profile_in: UserProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    for field, value in profile_in.model_dump(exclude_unset=True).items():
        setattr(current_user, field, value)
    add_audit_log(
        db,
        request,
        action="profile_update",
        target_type="user",
        target_id=current_user.id,
        actor_id=current_user.id,
        metadata={"fields": list(profile_in.model_fields_set)},
    )
    db.commit()
    db.refresh(current_user)
    return current_user


@router.get("/me/export")
def export_my_data(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    registrations = db.query(Registration).filter(
        Registration.user_id == current_user.id
    ).order_by(Registration.created_at.asc()).all()
    attendances = db.query(Attendance).filter(
        Attendance.user_id == current_user.id
    ).order_by(Attendance.timestamp.asc()).all()

    data = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "account": {
            "id": str(current_user.id),
            "email": current_user.email,
            "full_name": current_user.full_name,
            "role": current_user.role,
            "created_at": current_user.created_at.isoformat(),
            "face_enrolled": bool(current_user.face_reference_path and current_user.face_consent_at),
            "face_consent_at": current_user.face_consent_at.isoformat() if current_user.face_consent_at else None,
        },
        "registrations": [
            {
                "id": str(registration.id),
                "facility_id": str(registration.facility_id),
                "sport_id": str(registration.sport_id),
                "status": registration.status,
                "payment_status": registration.payment_status,
                "amount_paid": str(registration.amount_paid) if registration.amount_paid is not None else None,
                "paid_at": registration.paid_at.isoformat() if registration.paid_at else None,
                "payment_reference": registration.payment_reference,
                "registration_month": registration.registration_month.isoformat()
                if registration.registration_month else None,
                "membership_expires_at": registration.membership_expires_at.isoformat()
                if registration.membership_expires_at else None,
                "created_at": registration.created_at.isoformat(),
                "doctor_letter_url": f"/api/v1/registrations/{registration.id}/letter"
                if registration.doctor_letter_path else None,
            }
            for registration in registrations
        ],
        "attendance": [
            {
                "id": str(attendance.id),
                "facility_id": str(attendance.facility_id),
                "sport_id": str(attendance.sport_id),
                "type": attendance.type,
                "verification_method": attendance.verification_method,
                "timestamp": attendance.timestamp.isoformat(),
            }
            for attendance in attendances
        ],
    }
    return JSONResponse(
        content=data,
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": 'attachment; filename="playgov-data-export.json"',
        },
    )


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_account(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == "super_admin":
        active_super_admins = db.query(User).filter(
            User.role == "super_admin",
            User.is_active.is_(True),
        ).count()
        if active_super_admins <= 1:
            raise HTTPException(
                status_code=409,
                detail="The last active super admin cannot delete their own account.",
            )

    letter_paths = [
        path for (path,) in db.query(Registration.doctor_letter_path).filter(
            Registration.user_id == current_user.id,
            Registration.doctor_letter_path.isnot(None),
        ).all()
    ]
    face_path = current_user.face_reference_path
    add_audit_log(
        db,
        request,
        action="user_self_delete",
        target_type="user",
        target_id=current_user.id,
        actor_id=None,
        metadata={"registration_count": len(letter_paths)},
    )
    db.query(Attendance).filter(Attendance.user_id == current_user.id).delete(
        synchronize_session=False
    )
    db.query(Registration).filter(Registration.user_id == current_user.id).delete(
        synchronize_session=False
    )
    db.query(RefreshToken).filter(RefreshToken.user_id == current_user.id).delete(
        synchronize_session=False
    )
    db.query(AuditLog).filter(AuditLog.actor_id == current_user.id).update(
        {AuditLog.actor_id: None},
        synchronize_session=False,
    )
    db.delete(current_user)
    db.commit()
    remove_registration_letter_files(letter_paths)
    if face_path:
        face_reference_file(face_path).unlink(missing_ok=True)
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        domain=settings.COOKIE_DOMAIN,
        path="/api/v1/auth",
        secure=settings.COOKIE_SECURE,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
