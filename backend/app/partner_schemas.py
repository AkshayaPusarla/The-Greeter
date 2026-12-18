from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator

class PartnerRequestCreateIn(BaseModel):
    requested_at: datetime
    operator_notes: str | None = Field(default=None, max_length=2000)

    @field_validator("requested_at")
    @classmethod
    def require_timezone(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("requested_at must include a timezone offset.")
        return value

class PartnerRequestApproveIn(BaseModel):
    approved_by: str = Field(min_length=1, max_length=120)

class PartnerDeskDecisionIn(BaseModel):
    decision: Literal["confirm", "alternate", "decline"]
    decided_by: str = Field(default="simulated_partner_desk", min_length=1, max_length=120)
    reference: str | None = Field(default=None, max_length=120)
    details: dict = Field(default_factory=dict)

class AlternateResponseIn(BaseModel):
    accepted: bool
    responded_by: str = Field(default="simulated_guest", min_length=1, max_length=120)

class PartnerRequestOut(BaseModel):
    id: int
    journey_id: int
    route_type: str
    partner_name: str | None
    contact_method: str | None
    contact_value: str | None
    request_payload: dict
    status: str
    approved_by: str | None
    approved_at: datetime | None
    submission_count: int
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime
