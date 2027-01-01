import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
from jose import JWTError, jwt

from app.core.config import settings

PREHASH_PREFIX = "$playgov-sha256$"


def _password_bytes(password: str) -> bytes:
    digest = hashlib.sha256(password.encode("utf-8")).digest()
    return base64.b64encode(digest)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if hashed_password.startswith(PREHASH_PREFIX):
        password_bytes = _password_bytes(plain_password)
        hash_bytes = hashed_password[len(PREHASH_PREFIX):].encode("ascii")
    else:
        password_bytes = plain_password.encode("utf-8")[:72]
        hash_bytes = hashed_password.encode("ascii")
    try:
        return bcrypt.checkpw(password_bytes, hash_bytes)
    except (ValueError, TypeError):
        return False


def get_password_hash(password: str) -> str:
    hashed = bcrypt.hashpw(_password_bytes(password), bcrypt.gensalt(rounds=12)).decode("ascii")
    return f"{PREHASH_PREFIX}{hashed}"


def create_access_token(
    user_id: str,
    token_version: int,
    expires_delta: Optional[timedelta] = None,
) -> str:
    now = datetime.now(timezone.utc)
    expires_at = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    secret = settings.JWT_SECRET
    if not secret:
        raise RuntimeError("JWT_SECRET is not configured.")
    claims = {
        "sub": user_id,
        "type": "access",
        "ver": token_version,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": secrets.token_urlsafe(16),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
    }
    return jwt.encode(claims, secret, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> Optional[dict]:
    secret = settings.JWT_SECRET
    if not secret:
        return None
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[settings.ALGORITHM],
            issuer=settings.JWT_ISSUER,
            audience=settings.JWT_AUDIENCE,
        )
    except JWTError:
        return None
    if (
        payload.get("type") != "access"
        or not isinstance(payload.get("sub"), str)
        or not isinstance(payload.get("ver"), int)
        or not isinstance(payload.get("jti"), str)
        or not isinstance(payload.get("iat"), int)
        or not isinstance(payload.get("exp"), int)
    ):
        return None
    return payload
