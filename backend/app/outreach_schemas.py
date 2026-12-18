from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field

Channel = Literal["email", "sms"]

class CommunicationPreferenceIn(BaseModel):
    email_allowed: bool = False
    sms_allowed: bool = False
    preferred_channel: Channel | None = None

class CommunicationPreferenceOut(BaseModel):
    journey_id: int
    email_allowed: bool
    sms_allowed: bool
    preferred_channel: Channel | None
    stopped: bool
    stop_reason: str | None = None

class DraftOutreachIn(BaseModel):
    channel: Channel
    message_type: Literal["initial", "follow_up"] = "initial"

class DraftFinalOutcomeIn(BaseModel):
    channel: Channel

class OutreachEditIn(BaseModel):
    subject: str | None = Field(default=None, max_length=200)
    body: str = Field(min_length=1, max_length=5000)

class ApproveOutreachIn(BaseModel):
    approved_by: str = Field(min_length=1, max_length=120)

class OutreachMessageOut(BaseModel):
    id: int
    journey_id: int
    channel: Channel
    touch_number: int
    message_type: str
    subject: str | None
    body: str
    status: str
    approved_by: str | None
    approved_at: datetime | None
    simulated_sent_at: datetime | None
    created_at: datetime
