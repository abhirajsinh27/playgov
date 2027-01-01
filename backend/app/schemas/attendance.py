import uuid
from datetime import date, datetime, time
from typing import Optional, List
from pydantic import BaseModel, field_validator
from app.schemas.auth import UserRead
from app.schemas.facility import FacilityRead
from app.schemas.sport import SportRead

class AttendanceCreate(BaseModel):
    facility_id: uuid.UUID
    sport_id: uuid.UUID

class KioskMemberRead(BaseModel):
    registration_id: uuid.UUID
    user_id: uuid.UUID
    full_name: Optional[str] = None

class AttendanceRead(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    facility_id: uuid.UUID
    sport_id: uuid.UUID
    type: str  # 'in' or 'out'
    verification_method: str = "manual"
    recorded_by_user_id: Optional[uuid.UUID] = None
    recorded_by_user: Optional[UserRead] = None
    timestamp: datetime
    user: Optional[UserRead] = None
    facility: Optional[FacilityRead] = None
    sport: Optional[SportRead] = None

    class Config:
        from_attributes = True


class KioskAttendanceResult(BaseModel):
    attendance_id: uuid.UUID
    user_id: uuid.UUID
    full_name: Optional[str] = None
    facility_name: str
    sport_name: str
    timestamp: datetime
    verification_method: str

class AttendanceSummary(BaseModel):
    total_checkins: int
    total_checkouts: int
    unique_users: int
    breakdown_by_sport: List[dict]
    breakdown_by_facility: List[dict]
    recent_activity: List[AttendanceRead]


class MonthlyAttendanceDay(BaseModel):
    date: date
    status: str  # present | absent | holiday | closed | upcoming | today | not_member
    entry_time: Optional[str] = None  # HH:MM in IST
    holiday_reason: Optional[str] = None
    recorded_by_name: Optional[str] = None


class MonthlyAttendanceSummary(BaseModel):
    scheduled_days: int
    present: int
    absent: int
    percentage: float


class MonthlyAttendanceResponse(BaseModel):
    registration_id: uuid.UUID
    month: str  # YYYY-MM
    facility_id: uuid.UUID
    facility_name: str
    sport_id: uuid.UUID
    sport_name: str
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    operating_days: List[int]
    paid_at: Optional[datetime] = None
    membership_expires_at: Optional[datetime] = None
    is_expired: bool
    valid_months: List[str]
    days: List[MonthlyAttendanceDay]
    summary: MonthlyAttendanceSummary


class TodayMemberStatus(BaseModel):
    registration_id: uuid.UUID
    user_id: uuid.UUID
    full_name: Optional[str] = None
    email: str
    arrived: bool
    attendance_id: Optional[uuid.UUID] = None
    entry_time: Optional[str] = None
    verification_method: Optional[str] = None


class TodaySportBoard(BaseModel):
    sport_id: uuid.UUID
    sport_name: str
    facility_id: uuid.UUID
    facility_name: str
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    operating_days: List[int]
    is_operating_day: bool
    is_holiday: bool
    holiday_reason: Optional[str] = None
    is_temporarily_closed: bool = False
    closure_reason: Optional[str] = None
    expected_count: int
    arrived_count: int
    not_arrived_count: int
    members: List[TodayMemberStatus]


class ManualEntryCorrectionRequest(BaseModel):
    registration_id: uuid.UUID
    reason: str
    identity_verified: bool

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("A reason is required for manual entry.")
        return cleaned


class UndoEntryRequest(BaseModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("A reason is required to undo an entry.")
        return cleaned
