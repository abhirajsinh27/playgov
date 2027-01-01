import uuid
from typing import Generator, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import decode_access_token
from app.models.user import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
optional_oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)

COMPLEX_MANAGER_ROLES = {"complex_manager"}


def _user_from_token(db: Session, token: str) -> Optional[User]:
    payload = decode_access_token(token)
    if payload is None:
        return None
    try:
        user_id = uuid.UUID(payload["sub"])
    except (ValueError, TypeError):
        return None
    user = db.query(User).filter(User.id == user_id).first()
    if (
        user is None
        or not user.is_active
        or user.token_version != payload["ver"]
    ):
        return None
    return user


def get_optional_user(
    db: Session = Depends(get_db),
    token: Optional[str] = Depends(optional_oauth2_scheme),
) -> Optional[User]:
    if not token:
        return None
    return _user_from_token(db, token)


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    user = _user_from_token(db, token)
    if user is None:
        raise credentials_exception
    if user.must_change_password and request.url.path != "/api/v1/auth/set-password":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Set a new password before continuing.",
        )
    return user


def get_current_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role not in COMPLEX_MANAGER_ROLES | {"super_admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Complex manager or super admin privileges required",
        )
    return current_user


def get_current_super_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "super_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the Super Admin is authorized to manage manager accounts.",
        )
    return current_user
