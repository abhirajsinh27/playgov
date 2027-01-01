import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Date, ForeignKey, Numeric, UniqueConstraint, Index
from sqlalchemy.orm import relationship
from app.core.db import Base
from app.models.types import GUID, UTCDateTime

class Registration(Base):
    __tablename__ = "registrations"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "facility_id",
            "sport_id",
            "registration_month",
            name="uq_registrations_user_facility_sport_month"
        ),
        Index("ix_registrations_user_status", "user_id", "status"),
        Index("ix_registrations_facility_sport_status", "facility_id", "sport_id", "status"),
        Index(
            "ix_registrations_facility_membership",
            "facility_id",
            "status",
            "payment_status",
            "membership_expires_at",
        ),
    )

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    facility_id = Column(GUID(), ForeignKey("facilities.id", ondelete="RESTRICT"), nullable=False)
    sport_id = Column(GUID(), ForeignKey("sports.id", ondelete="RESTRICT"), nullable=False)
    doctor_letter_path = Column(String, nullable=True)
    status = Column(String, default="pending", nullable=False)  # 'pending', 'approved', 'rejected', 'suspended'
    rejection_reason = Column(String, nullable=True)
    suspended_at = Column(UTCDateTime(), nullable=True)
    suspension_reason = Column(String, nullable=True)
    payment_status = Column(String, default="unpaid", nullable=False)  # 'unpaid', 'paid'
    amount_paid = Column(Numeric(10, 2), nullable=True)
    paid_at = Column(UTCDateTime(), nullable=True)
    payment_reference = Column(String, nullable=True)
    receipt_number = Column(String, nullable=True, unique=True, index=True)
    razorpay_order_id = Column(String, nullable=True, unique=True, index=True)
    razorpay_order_created_at = Column(UTCDateTime(), nullable=True)
    payment_amount = Column(Numeric(10, 2), nullable=True)
    registration_month = Column(Date, nullable=True)
    membership_expires_at = Column(UTCDateTime(), nullable=True)
    created_at = Column(UTCDateTime(), default=lambda: datetime.now(timezone.utc), nullable=False)

    user = relationship("User", back_populates="registrations")
    facility = relationship("Facility", back_populates="registrations")
    sport = relationship("Sport", back_populates="registrations")
