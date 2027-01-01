import uuid

import pytest
from fastapi import HTTPException

from app.core.registration_access import (
    require_manager_registration_scope,
    require_registration_access,
)
from app.models.registration import Registration
from app.models.user import User


def _user(role: str, facility_id: uuid.UUID | None = None, user_id: uuid.UUID | None = None) -> User:
    user_id = user_id or uuid.uuid4()
    return User(
        id=user_id,
        email=f"{user_id}@example.com",
        hashed_password="test-hash",
        role=role,
        facility_id=facility_id,
    )


def test_registration_access_allows_owner_assigned_manager_and_super_admin():
    citizen_id = uuid.uuid4()
    facility_id = uuid.uuid4()
    registration = Registration(user_id=citizen_id, facility_id=facility_id, sport_id=uuid.uuid4())

    require_registration_access(
        _user("citizen", user_id=citizen_id),
        registration,
        "Not allowed",
    )
    require_registration_access(
        _user("complex_manager", facility_id=facility_id),
        registration,
        "Not allowed",
    )
    require_registration_access(
        _user("super_admin"),
        registration,
        "Not allowed",
    )


def test_registration_access_rejects_non_owner_and_other_complex_manager():
    registration = Registration(
        user_id=uuid.uuid4(),
        facility_id=uuid.uuid4(),
        sport_id=uuid.uuid4(),
    )

    with pytest.raises(HTTPException) as citizen_error:
        require_registration_access(
            _user("citizen"),
            registration,
            "Not allowed",
        )
    assert citizen_error.value.status_code == 403

    with pytest.raises(HTTPException) as manager_error:
        require_registration_access(
            _user("complex_manager", facility_id=uuid.uuid4()),
            registration,
            "Not allowed",
        )
    assert manager_error.value.status_code == 403

    with pytest.raises(HTTPException) as scope_error:
        require_manager_registration_scope(
            _user("complex_manager", facility_id=uuid.uuid4()),
            registration,
        )
    assert scope_error.value.status_code == 403

    require_manager_registration_scope(
        _user("complex_manager", facility_id=registration.facility_id),
        registration,
    )
