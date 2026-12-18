from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

RelationshipStatus = Literal["unconfirmed", "active", "inactive"]

RouteType = Literal[
    "honors_golf", "partner_online", "request_form", "phone", "email",
    "ballot", "walk_up", "member_desk", "no_route"
]


class ResortRegistryIn(BaseModel):
    resort_external_id: str = Field(min_length=1, max_length=100)
    resort_name: str = Field(min_length=1, max_length=180)
    partner_name: str | None = Field(default=None, max_length=180)
    timezone: str = "UTC"
    route_type: RouteType = "no_route"
    relationship_status: RelationshipStatus = "unconfirmed"
    relationship_evidence: str | None = None
    contact_method: Literal["email", "phone", "url", "desk"] | None = None
    contact_value: str | None = Field(default=None, max_length=255)
    operating_days: list[str] = Field(default_factory=lambda: ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])
    opening_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    closing_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    required_fields: list[str] = Field(default_factory=list)
    eligibility_rules: dict = Field(default_factory=dict)
    language: str = "en"
    active: bool = True
    verified: bool = False
    verification_notes: str | None = None

    @model_validator(mode="after")
    def require_evidence_for_active_relationship(self):
        if self.relationship_status == "active" and not (self.relationship_evidence or "").strip():
            raise ValueError("An active partnership requires recorded relationship evidence.")
        return self

    @field_validator("operating_days")
    @classmethod
    def validate_days(cls, value):
        allowed = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
        if not set(value).issubset(allowed):
            raise ValueError("operating_days contains an invalid weekday.")
        return value


class ResortRegistryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    resort_external_id: str
    resort_name: str
    partner_name: str | None
    timezone: str
    route_type: str
    relationship_status: str
    relationship_evidence: str | None
    contact_method: str | None
    contact_value: str | None
    operating_days: list[str]
    opening_time: str | None
    closing_time: str | None
    required_fields: list[str]
    eligibility_rules: dict
    language: str
    active: bool
    verified: bool
    verification_notes: str | None
    verified_at: datetime | None


class RouteResolveIn(BaseModel):
    resort_external_id: str = Field(min_length=1, max_length=100)
    requested_at: datetime
    player_count: int | None = Field(default=2, ge=1, le=8)
    guest_is_member: bool = False
    handicap: str | None = None
    guest_details: dict = Field(default_factory=dict)

    @field_validator("requested_at")
    @classmethod
    def require_timezone(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("requested_at must include a timezone offset.")
        return value

class RouteDecisionOut(BaseModel):
    resort_external_id: str
    resort_name: str | None
    decision: Literal["route_selected", "needs_registry_review", "needs_guest_details", "ineligible", "outside_operating_hours", "no_route"]
    route_type: str | None
    partner_name: str | None
    required_fields: list[str]
    missing_fields: list[str]
    reason: str
    verified: bool
