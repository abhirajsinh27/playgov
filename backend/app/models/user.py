import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Boolean, ForeignKey, Integer, Date
from sqlalchemy.orm import relationship
from app.core.db import Base
from app.models.types import GUID, UTCDateTime

class User(Base):
    __tablename__ = "users"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    email = Column(String, unique=True, nullable=False, index=True)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    date_of_birth = Column(Date, nullable=True)
    address = Column(String, nullable=True)
    emergency_contact_name = Column(String, nullable=True)
    emergency_contact_phone = Column(String, nullable=True)
    role = Column(String, default="citizen", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    must_change_password = Column(Boolean, default=False, nullable=False)
    token_version = Column(Integer, default=0, nullable=False)
    facility_id = Column(GUID(), ForeignKey("facilities.id", ondelete="SET NULL"), nullable=True)
    face_reference_path = Column(String, nullable=True)
    face_consent_at = Column(UTCDateTime(), nullable=True)
    created_at = Column(UTCDateTime(), default=lambda: datetime.now(timezone.utc), nullable=False)

    registrations = relationship("Registration", back_populates="user", cascade="all, delete-orphan")
    attendances = relationship(
        "Attendance",
        back_populates="user",
        foreign_keys="Attendance.user_id",
        cascade="all, delete-orphan",
    )
    facility = relationship("Facility")
