import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, ForeignKey, Index
from sqlalchemy.orm import relationship
from app.core.db import Base
from app.models.types import GUID, UTCDateTime

class Attendance(Base):
    __tablename__ = "attendance"
    __table_args__ = (
        Index("ix_attendance_user_facility_sport_timestamp", "user_id", "facility_id", "sport_id", "timestamp"),
        Index("ix_attendance_facility_sport_timestamp", "facility_id", "sport_id", "timestamp"),
    )

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    facility_id = Column(GUID(), ForeignKey("facilities.id", ondelete="RESTRICT"), nullable=False)
    sport_id = Column(GUID(), ForeignKey("sports.id", ondelete="RESTRICT"), nullable=False)
    type = Column(String, nullable=False)  # 'in' or 'out'
    verification_method = Column(String, default="manual", nullable=False)
    recorded_by_user_id = Column(GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    timestamp = Column(UTCDateTime(), default=lambda: datetime.now(timezone.utc), nullable=False)

    user = relationship("User", back_populates="attendances", foreign_keys=[user_id])
    facility = relationship("Facility", back_populates="attendances")
    sport = relationship("Sport", back_populates="attendances")
    recorded_by_user = relationship("User", foreign_keys=[recorded_by_user_id])
