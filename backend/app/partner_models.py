from datetime import datetime, timezone
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base

def utc_now():
    return datetime.now(timezone.utc)

class PartnerRequest(Base):
    __tablename__ = "partner_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    journey_id: Mapped[int] = mapped_column(ForeignKey("guest_journeys.id"), index=True)
    route_type: Mapped[str] = mapped_column(String(40))
    partner_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    contact_method: Mapped[str | None] = mapped_column(String(40), nullable=True)
    contact_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    request_payload: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="draft")
    approved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submission_count: Mapped[int] = mapped_column(Integer, default=0)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

class PartnerDeskDecision(Base):
    __tablename__ = "partner_desk_decisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_request_id: Mapped[int] = mapped_column(ForeignKey("partner_requests.id"), index=True)
    decision: Mapped[str] = mapped_column(String(20))
    reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    details: Mapped[str] = mapped_column(Text, default="{}")
    decided_by: Mapped[str] = mapped_column(String(120), default="simulated_partner_desk")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
