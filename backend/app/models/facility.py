import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer
from sqlalchemy.orm import relationship
from app.core.db import Base
from app.models.types import GUID, UTCDateTime

class Facility(Base):
    __tablename__ = "facilities"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False, index=True)
    address = Column(String, nullable=True)
    contact_number = Column(String, nullable=True)
    capacity = Column(Integer, nullable=True)
    description = Column(String, nullable=True)
    created_at = Column(UTCDateTime(), default=lambda: datetime.now(timezone.utc), nullable=False)

    sports = relationship("Sport", back_populates="facility", cascade="all, delete-orphan")
    registrations = relationship("Registration", back_populates="facility")
    attendances = relationship("Attendance", back_populates="facility")
