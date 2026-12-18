from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field

class GuestResponseIn(BaseModel):
    external_response_id: str = Field(min_length=1, max_length=140)
    channel: Literal["email", "sms"]
    message_id: int | None = None
    text: str = Field(min_length=1, max_length=10000)

class GuestResponseOut(BaseModel):
    id: int
    external_response_id: str
    journey_id: int
    channel: Literal["email", "sms"]
    source_message_id: int | None
    raw_text: str
    intent: str
    extracted_details: dict
    missing_fields: list[str]
    requires_operator_review: bool
    created_at: datetime
