import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Optional
from pydantic import BaseModel, Field, ValidationInfo, field_validator
from app.schemas.auth import UserRead
from app.schemas.facility import FacilityRead
from app.schemas.sport import SportRead

class RegistrationBase(BaseModel):
    facility_id: uuid.UUID
    sport_id: uuid.UUID

class RegistrationCreate(RegistrationBase):
    pass

class RegistrationRead(RegistrationBase):
    id: uuid.UUID
    user_id: uuid.UUID
    doctor_letter_path: Optional[str] = None
    status: str
    rejection_reason: Optional[str] = None
    suspended_at: Optional[datetime] = None
    suspension_reason: Optional[str] = None
    payment_status: str = "unpaid"
    amount_paid: Optional[float] = None
    paid_at: Optional[datetime] = None
    payment_reference: Optional[str] = None
    receipt_number: Optional[str] = None
    registration_month: Optional[date] = None
    membership_expires_at: Optional[datetime] = None
    created_at: datetime
    user: Optional[UserRead] = None
    facility: Optional[FacilityRead] = None
    sport: Optional[SportRead] = None

    class Config:
        from_attributes = True

    @field_validator("doctor_letter_path")
    @classmethod
    def use_authorized_document_endpoint(
        cls, value: Optional[str], info: ValidationInfo
    ) -> Optional[str]:
        registration_id = info.data.get("id")
        if value and registration_id:
            return f"/api/v1/registrations/{registration_id}/letter"
        return value

class RegistrationStatusUpdate(BaseModel):
    status: str

class RazorpayOrderRead(BaseModel):
    order_id: str
    amount: int
    currency: str
    key_id: str
    description: str

class RazorpayPaymentVerification(BaseModel):
    razorpay_order_id: str = Field(min_length=1, max_length=128)
    razorpay_payment_id: str = Field(min_length=1, max_length=128)
    razorpay_signature: str = Field(min_length=1, max_length=256)


class RejectRegistrationRequest(BaseModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Rejection reason is required.")
        return cleaned


class SuspendRegistrationRequest(BaseModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Suspension reason is required.")
        return cleaned


class ReceiptRead(BaseModel):
    receipt_number: str
    registration_id: uuid.UUID
    citizen_name: str
    citizen_email: str
    complex_name: str
    sport_name: str
    amount_paid: float
    paid_at: datetime
    valid_from: datetime
    valid_until: datetime
    payment_reference: Optional[str] = None


class CitizenNoticeRead(BaseModel):
    id: str
    type: str
    title: str
    message: str
    registration_id: Optional[uuid.UUID] = None
    severity: str = "info"
