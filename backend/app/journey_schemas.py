from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

JourneyStatus = Literal[
    "reservation_received", "reservation_updated", "reservation_cancelled",
    "ready_for_routing", "needs_guest_details", "needs_registry_review",
    "outside_operating_hours", "ineligible", "no_route",
    "awaiting_guest_response", "awaiting_partner", "partner_alternate_offered",
    "experience_confirmed", "experience_declined", "closed"
]

class JourneyUpdateIn(BaseModel):
    status: JourneyStatus | None = None
    next_action: str | None = Field(default=None, min_length=1, max_length=120)
    experience_type: Literal["golf", "spa"] | None = None
    guest_details: dict | None = None
    missing_fields: list[str] | None = None

class JourneyRouteResolveIn(BaseModel):
    requested_at: datetime
    guest_is_member: bool = False
    handicap: str | None = Field(default=None, max_length=80)

    @field_validator("requested_at")
    @classmethod
    def require_timezone(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("requested_at must include a timezone offset.")
        return value

class JourneyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    reservation_id: int
    reservation_external_id: str
    guest_name: str
    guest_email: str | None
    guest_phone: str | None
    resort_external_id: str
    resort_name: str
    check_in: str
    check_out: str
    reservation_status: str
    status: str
    experience_type: str
    next_action: str
    missing_fields: list[str]
    guest_details: dict
    reservation_evidence: dict
    route_decision: dict | None
    last_event_id: str | None
    created_at: datetime
    updated_at: datetime
