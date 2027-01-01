from http.cookies import SimpleCookie
from datetime import datetime, timezone
import uuid

from fastapi import HTTPException, Response
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request

import app.models
from app.api.deps import _user_from_token
from app.api.v1.auth import REFRESH_COOKIE_NAME, login, logout_all, refresh
from app.core.db import Base
from app.core.security import create_access_token, get_password_hash, verify_password
from app.models.security import AuditLog, RefreshToken
from app.models.user import User
from app.schemas.auth import UserCreate, UserLogin


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def make_request(cookie=None):
    headers = [
        (b"x-requested-with", b"playgov"),
        (b"user-agent", b"pytest"),
    ]
    if cookie:
        headers.append((b"cookie", f"{REFRESH_COOKIE_NAME}={cookie}".encode()))
    return Request({
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": "/api/v1/auth",
        "raw_path": b"/api/v1/auth",
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 5000),
        "server": ("testserver", 443),
    })


def cookie_value(response):
    cookie = SimpleCookie()
    cookie.load(response.headers["set-cookie"])
    return cookie[REFRESH_COOKIE_NAME].value


def create_test_user(db):
    user = User(
        email="citizen@example.com",
        hashed_password=get_password_hash("correct-password-123"),
        role="citizen",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_refresh_rotates_tokens_and_reuse_revokes_the_family(db):
    user = create_test_user(db)
    login_response = Response()
    login_result = login(
        UserLogin(email=user.email, password="correct-password-123"),
        make_request(),
        login_response,
        db,
    )
    original_cookie = cookie_value(login_response)
    original = db.query(RefreshToken).one()

    refresh_response = Response()
    refreshed = refresh(
        make_request(original_cookie),
        refresh_response,
        None,
        db,
    )
    replacement_cookie = cookie_value(refresh_response)
    replacement = db.query(RefreshToken).filter(
        RefreshToken.id == original.replaced_by
    ).one()

    assert replacement_cookie != original_cookie
    assert original.revoked_at is not None
    assert refreshed["access_token"] != login_result["access_token"]

    with pytest.raises(HTTPException) as raised:
        refresh(make_request(original_cookie), Response(), None, db)

    assert raised.value.status_code == 401
    db.refresh(replacement)
    assert replacement.revoked_at is not None


def test_access_token_version_invalidates_existing_tokens(db):
    user = create_test_user(db)
    token = create_access_token(str(user.id), user.token_version)

    assert _user_from_token(db, token) is user
    user.token_version += 1
    db.commit()

    assert _user_from_token(db, token) is None


def test_logout_all_revokes_every_refresh_session_and_invalidates_access_tokens(db):
    user = create_test_user(db)
    sessions = [
        RefreshToken(
            user_id=user.id,
            family_id=uuid.uuid4(),
            token_hash=f"{index:064x}",
            expires_at=datetime.now(timezone.utc),
            family_expires_at=datetime.now(timezone.utc),
        )
        for index in range(2)
    ]
    db.add_all(sessions)
    db.commit()
    old_token = create_access_token(str(user.id), user.token_version)
    response = Response()

    logout_all(make_request(), response, user, db)

    for session in sessions:
        db.refresh(session)
        assert session.revoked_at is not None
    db.refresh(user)
    assert user.token_version == 1
    assert _user_from_token(db, old_token) is None
    assert db.query(AuditLog).filter(AuditLog.action == "logout_all").count() == 1
    assert response.status_code == 204


def test_new_password_hashes_handle_long_passwords():
    password = "letter123-" * 20
    hashed = get_password_hash(password)

    assert verify_password(password, hashed)
    assert not verify_password(password + "different", hashed)


def test_public_user_schema_discards_role_and_facility_fields():
    user = UserCreate(
        email="  CITIZEN@example.com ",
        password="secure-password-123",
        role="super_admin",
        facility_id=str(uuid.uuid4()),
    )

    assert user.email == "citizen@example.com"
    assert not hasattr(user, "role")
    assert not hasattr(user, "facility_id")
