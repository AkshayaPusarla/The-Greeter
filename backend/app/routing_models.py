import json
from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base


def utc_now():
    return datetime.now(timezone.utc)


class ResortRegistryEntry(Base):
    __tablename__ = "resort_registry"

    id: Mapped[int] = mapped_column(primary_key=True)
    resort_external_id: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    resort_name: Mapped[str] = mapped_column(String(180))
    partner_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    timezone: Mapped[str] = mapped_column(String(80), default="UTC")
    route_type: Mapped[str] = mapped_column(String(40), default="no_route")
    relationship_status: Mapped[str] = mapped_column(String(24), default="unconfirmed")
    relationship_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_method: Mapped[str | None] = mapped_column(String(40), nullable=True)
    contact_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    operating_days: Mapped[str] = mapped_column(Text, default='["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]')
    opening_time: Mapped[str | None] = mapped_column(String(5), nullable=True)
    closing_time: Mapped[str | None] = mapped_column(String(5), nullable=True)
    required_fields: Mapped[str] = mapped_column(Text, default="[]")
    eligibility_rules: Mapped[str] = mapped_column(Text, default="{}")
    language: Mapped[str] = mapped_column(String(20), default="en")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class RouteDecisionLog(Base):
    __tablename__ = "route_decision_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    resort_external_id: Mapped[str] = mapped_column(String(100), index=True)
    decision: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(Text)
    route_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
