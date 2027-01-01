import uuid
from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, String, ForeignKey, Numeric, Time, JSON, Integer
from sqlalchemy.orm import relationship
from app.core.db import Base
from app.models.types import GUID, UTCDateTime

DEFAULT_OPERATING_DAYS = [0, 1, 2, 3, 4, 5]

class Sport(Base):
    __tablename__ = "sports"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    facility_id = Column(GUID(), ForeignKey("facilities.id", ondelete="CASCADE"), nullable=False)
    name = Column(String, nullable=False)
    description = Column(String, nullable=True)
    monthly_price = Column(Numeric(10, 2), nullable=True)
    start_time = Column(Time, nullable=True)
    end_time = Column(Time, nullable=True)
    operating_days = Column(JSON, nullable=False, default=lambda: list(DEFAULT_OPERATING_DAYS))
    capacity = Column(Integer, nullable=True)
    is_temporarily_closed = Column(Boolean, default=False, nullable=False)
    closure_reason = Column(String, nullable=True)
    created_at = Column(UTCDateTime(), default=lambda: datetime.now(timezone.utc), nullable=False)

    facility = relationship("Facility", back_populates="sports")
    registrations = relationship("Registration", back_populates="sport")
    attendances = relationship("Attendance", back_populates="sport")
