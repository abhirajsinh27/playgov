from fastapi import HTTPException

from app.models.registration import Registration
from app.models.user import User


def require_manager_registration_scope(
    manager: User,
    registration: Registration,
    detail: str = "You can only manage registrations for your assigned complex",
) -> None:
    if manager.role == "complex_manager" and manager.facility_id != registration.facility_id:
        raise HTTPException(status_code=403, detail=detail)


def require_registration_access(
    user: User,
    registration: Registration,
    detail: str,
) -> None:
    is_assigned_manager = (
        user.role == "complex_manager"
        and user.facility_id == registration.facility_id
    )
    if user.id != registration.user_id and user.role != "super_admin" and not is_assigned_manager:
        raise HTTPException(status_code=403, detail=detail)
