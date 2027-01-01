import uuid
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, field_validator


class HolidayCreate(BaseModel):
    date: date
    reason: str
    facility_id: Optional[uuid.UUID] = None

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Holiday reason is required.")
        return cleaned


class HolidayRead(BaseModel):
    id: uuid.UUID
    date: date
    reason: str
    facility_id: Optional[uuid.UUID] = None
    facility_name: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
