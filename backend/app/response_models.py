from datetime import datetime, timezone
from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base

def utc_now():
    return datetime.now(timezone.utc)

class GuestResponse(Base):
    __tablename__ = "guest_responses"
    __table_args__ = (UniqueConstraint("external_response_id", name="uq_guest_response_external_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    external_response_id: Mapped[str] = mapped_column(String(140), index=True)
    journey_id: Mapped[int] = mapped_column(ForeignKey("guest_journeys.id"), index=True)
    channel: Mapped[str] = mapped_column(String(10))
    source_message_id: Mapped[int | None] = mapped_column(ForeignKey("outreach_messages.id"), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text)
    intent: Mapped[str] = mapped_column(String(30))
    extracted_details: Mapped[str] = mapped_column(Text, default="{}")
    missing_fields: Mapped[str] = mapped_column(Text, default="[]")
    requires_operator_review: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
