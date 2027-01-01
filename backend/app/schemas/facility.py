import uuid
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, field_validator, model_validator
from app.schemas.sport import SportRead

class FacilityBase(BaseModel):
    name: str
    address: Optional[str] = None
    contact_number: Optional[str] = None
    capacity: Optional[int] = None
    description: Optional[str] = None

class FacilityCreate(FacilityBase):
    pass

class FacilityUpdate(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    contact_number: Optional[str] = None
    capacity: Optional[int] = Field(default=None, ge=0)
    description: Optional[str] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            raise ValueError("Facility name cannot be empty.")
        name = value.strip()
        if not name:
            raise ValueError("Facility name cannot be empty.")
        return name

    @model_validator(mode="after")
    def require_update_fields(self):
        if not self.model_fields_set:
            raise ValueError("At least one facility field must be provided.")
        return self

class FacilityRead(FacilityBase):
    id: uuid.UUID
    created_at: datetime

    class Config:
        from_attributes = True

class FacilityWithSports(FacilityRead):
    sports: List[SportRead] = []
    manager_names: List[str] = Field(default_factory=list)

    class Config:
        from_attributes = True
