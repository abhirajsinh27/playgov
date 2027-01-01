from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.core.registration_files import remove_registration_letter_files
from app.models.registration import Registration


def purge_expired_letters(db: Session, retention_days: int = 180) -> int:
    if retention_days < 1:
        raise ValueError("retention_days must be positive.")
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    registrations = db.query(Registration).filter(
        Registration.doctor_letter_path.isnot(None),
        or_(
            and_(
                Registration.status == "rejected",
                Registration.created_at <= cutoff,
            ),
            and_(
                Registration.status == "approved",
                Registration.payment_status == "paid",
                Registration.membership_expires_at <= cutoff,
            ),
        ),
    ).all()
    paths = [registration.doctor_letter_path for registration in registrations]
    remove_registration_letter_files(paths)
    for registration in registrations:
        registration.doctor_letter_path = None
    db.commit()
    return len(registrations)
