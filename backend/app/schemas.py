from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ReservationEventIn(BaseModel):
    event_id: str = Field(min_length=1, max_length=140)
    event_type: Literal["reservation.created", "reservation.updated", "reservation.cancelled"]
    reservation_id: str = Field(min_length=1, max_length=120)
    guest_name: str = Field(min_length=1, max_length=160)
    guest_email: str | None = None
    guest_phone: str | None = None
    resort_id: str = Field(min_length=1, max_length=100)
    resort_name: str = Field(min_length=1, max_length=180)
    resort_timezone: str = "UTC"
    check_in: date
    check_out: date
    source: str = "simulator"


class EventResult(BaseModel):
    event_id: str
    reservation_id: str
    event_type: str
    processing_status: str
    message: str


class ReservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    external_id: str
    check_in: str
    check_out: str
    status: str
    source: str
    guest_name: str
    resort_name: str
    journey_status: str | None
