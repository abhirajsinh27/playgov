import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, Date, ForeignKey, String
from sqlalchemy.orm import relationship
from app.core.db import Base
from app.models.types import GUID, UTCDateTime


class FacilityHoliday(Base):
    __tablename__ = "facility_holidays"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    date = Column(Date, nullable=False, index=True)
    reason = Column(String, nullable=False)
    facility_id = Column(GUID(), ForeignKey("facilities.id", ondelete="CASCADE"), nullable=True, index=True)
    created_by = Column(GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(UTCDateTime(), default=lambda: datetime.now(timezone.utc), nullable=False)

    facility = relationship("Facility")
