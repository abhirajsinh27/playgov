import uuid
from datetime import datetime, time
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator, model_validator


def _validate_operating_days_list(days: Optional[List[int]]) -> Optional[List[int]]:
    if days is None:
        return None
    if not days:
        raise ValueError("At least one operating day is required.")
    normalized = sorted(set(days))
    if any(day < 0 or day > 6 for day in normalized):
        raise ValueError("Operating days must be integers from 0 (Monday) to 6 (Sunday).")
    return normalized


class SportBase(BaseModel):
    name: str
    description: Optional[str] = None
    monthly_price: Optional[float] = None
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    operating_days: List[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4, 5])
    capacity: Optional[int] = Field(default=None, ge=1)
    is_temporarily_closed: bool = False
    closure_reason: Optional[str] = None

    @field_validator("operating_days", mode="before")
    @classmethod
    def validate_operating_days(cls, value):
        if value is None:
            return [0, 1, 2, 3, 4, 5]
        return _validate_operating_days_list(value)

class SportCreate(SportBase):
    monthly_price: float = Field(gt=0)
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def validate_schedule(self):
        if self.start_time >= self.end_time:
            raise ValueError("Sport end time must be later than start time")
        return self

class SportUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    monthly_price: Optional[float] = Field(default=None, gt=0)
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    operating_days: Optional[List[int]] = None
    capacity: Optional[int] = Field(default=None, ge=1)
    is_temporarily_closed: Optional[bool] = None
    closure_reason: Optional[str] = None

    @field_validator("operating_days")
    @classmethod
    def validate_operating_days(cls, value: Optional[List[int]]) -> Optional[List[int]]:
        if value is None:
            raise ValueError("Operating days cannot be empty.")
        return _validate_operating_days_list(value)

    @field_validator("monthly_price")
    @classmethod
    def validate_monthly_price(cls, value: Optional[float]) -> Optional[float]:
        if value is None:
            raise ValueError("Monthly membership price cannot be empty.")
        return value

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            raise ValueError("Sport name cannot be empty.")
        name = value.strip()
        if not name:
            raise ValueError("Sport name cannot be empty.")
        return name

    @model_validator(mode="after")
    def require_update_fields(self):
        if not self.model_fields_set:
            raise ValueError("At least one sport field must be provided.")
        return self

class SportScheduleUpdate(BaseModel):
    start_time: time
    end_time: time
    operating_days: Optional[List[int]] = None
    capacity: Optional[int] = Field(default=None, ge=1)
    is_temporarily_closed: Optional[bool] = None
    closure_reason: Optional[str] = None

    @field_validator("operating_days")
    @classmethod
    def validate_operating_days(cls, value: Optional[List[int]]) -> Optional[List[int]]:
        if value is None:
            return None
        return _validate_operating_days_list(value)

    @model_validator(mode="after")
    def validate_schedule(self):
        if self.start_time >= self.end_time:
            raise ValueError("Sport end time must be later than start time")
        return self

class SportRead(SportBase):
    id: uuid.UUID
    facility_id: uuid.UUID
    active_members_count: Optional[int] = None
    seats_left: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True
