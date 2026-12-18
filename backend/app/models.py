from datetime import datetime, timezone
from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

def utc_now():
    return datetime.now(timezone.utc)

class Guest(Base):
    __tablename__ = "guests"
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    reservations: Mapped[list["Reservation"]] = relationship(back_populates="guest")

class Resort(Base):
    __tablename__ = "resorts"
    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(180))
    timezone: Mapped[str] = mapped_column(String(80), default="UTC")
    reservations: Mapped[list["Reservation"]] = relationship(back_populates="resort")

class Reservation(Base):
    __tablename__ = "reservations"
    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    guest_id: Mapped[int] = mapped_column(ForeignKey("guests.id"))
    resort_id: Mapped[int] = mapped_column(ForeignKey("resorts.id"))
    check_in: Mapped[str] = mapped_column(String(10))
    check_out: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(30), default="confirmed")
    source: Mapped[str] = mapped_column(String(50), default="simulator")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
    guest: Mapped[Guest] = relationship(back_populates="reservations")
    resort: Mapped[Resort] = relationship(back_populates="reservations")
    journey: Mapped["GuestJourney | None"] = relationship(back_populates="reservation", uselist=False)

class ReservationEvent(Base):
    __tablename__ = "reservation_events"
    __table_args__ = (UniqueConstraint("event_id", name="uq_reservation_event_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(String(140), index=True)
    reservation_external_id: Mapped[str] = mapped_column(String(120), index=True)
    event_type: Mapped[str] = mapped_column(String(40))
    payload: Mapped[str] = mapped_column(Text)
    processing_status: Mapped[str] = mapped_column(String(30), default="processed")
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

class GuestJourney(Base):
    __tablename__ = "guest_journeys"
    id: Mapped[int] = mapped_column(primary_key=True)
    reservation_id: Mapped[int] = mapped_column(ForeignKey("reservations.id"), unique=True)
    status: Mapped[str] = mapped_column(String(40), default="reservation_received")
    experience_type: Mapped[str] = mapped_column(String(40), default="golf")
    next_action: Mapped[str] = mapped_column(String(120), default="validate_reservation")
    missing_fields: Mapped[str] = mapped_column(Text, default="[]")
    guest_details: Mapped[str] = mapped_column(Text, default="{}")
    reservation_evidence: Mapped[str] = mapped_column(Text, default="{}")
    route_decision: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_event_id: Mapped[str | None] = mapped_column(String(140), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
    reservation: Mapped[Reservation] = relationship(back_populates="journey")
