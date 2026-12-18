import json
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from .models import Guest, GuestJourney, Reservation, ReservationEvent, Resort
from .schemas import ReservationEventIn

class DuplicateEvent(Exception): pass
class ReservationNotFound(Exception): pass

def process_reservation_event(db: Session, event: ReservationEventIn) -> dict:
    if db.scalar(select(ReservationEvent).where(ReservationEvent.event_id == event.event_id)):
        raise DuplicateEvent(event.event_id)
    reservation = db.scalar(select(Reservation).where(Reservation.external_id == event.reservation_id))

    if event.event_type == "reservation.created":
        if reservation:
            raise ValueError("Reservation already exists; use reservation.updated for changes.")
        if event.check_out <= event.check_in:
            raise ValueError("Check-out must be later than check-in.")
        guest = db.scalar(select(Guest).where(Guest.email == event.guest_email)) if event.guest_email else None
        if not guest:
            guest = Guest(full_name=event.guest_name, email=event.guest_email, phone=event.guest_phone)
            db.add(guest)
            db.flush()
        resort = db.scalar(select(Resort).where(Resort.external_id == event.resort_id))
        if not resort:
            resort = Resort(external_id=event.resort_id, name=event.resort_name, timezone=event.resort_timezone)
            db.add(resort)
            db.flush()
        reservation = Reservation(
            external_id=event.reservation_id, guest_id=guest.id, resort_id=resort.id,
            check_in=event.check_in.isoformat(), check_out=event.check_out.isoformat(),
            status="confirmed", source=event.source,
        )
        db.add(reservation)
        db.flush()
        db.add(GuestJourney(
            reservation_id=reservation.id, status="reservation_received",
            experience_type="golf", next_action="validate_reservation",
            guest_details=json.dumps({
                "guest_name": event.guest_name, "guest_email": event.guest_email,
                "guest_phone": event.guest_phone, "player_count": None,
                "preferred_day": None, "preferred_time": None,
            }),
            reservation_evidence=json.dumps(event.model_dump(mode="json")),
            last_event_id=event.event_id,
        ))
    elif event.event_type == "reservation.updated":
        if not reservation:
            raise ReservationNotFound(event.reservation_id)
        if event.check_out <= event.check_in:
            raise ValueError("Check-out must be later than check-in.")
        reservation.check_in, reservation.check_out = event.check_in.isoformat(), event.check_out.isoformat()
        reservation.guest.full_name, reservation.guest.email, reservation.guest.phone = event.guest_name, event.guest_email, event.guest_phone
        reservation.resort.name, reservation.resort.timezone = event.resort_name, event.resort_timezone
        if reservation.journey:
            reservation.journey.status = "reservation_updated"
            reservation.journey.next_action = "revalidate_reservation"
            reservation.journey.reservation_evidence = json.dumps(event.model_dump(mode="json"))
            reservation.journey.last_event_id = event.event_id
    elif event.event_type == "reservation.cancelled":
        if not reservation:
            raise ReservationNotFound(event.reservation_id)
        reservation.status = "cancelled"
        if reservation.journey:
            reservation.journey.status = "reservation_cancelled"
            reservation.journey.next_action = "close_cancelled_journey"
            reservation.journey.reservation_evidence = json.dumps(event.model_dump(mode="json"))
            reservation.journey.last_event_id = event.event_id

    db.add(ReservationEvent(
        event_id=event.event_id, reservation_external_id=event.reservation_id,
        event_type=event.event_type, payload=json.dumps(event.model_dump(mode="json")),
        processing_status="processed",
    ))
    db.commit()
    return {"event_id":event.event_id,"reservation_id":event.reservation_id,"event_type":event.event_type,
            "processing_status":"processed","message":"Reservation event processed successfully."}

def list_reservations(db: Session):
    rows = db.scalars(select(Reservation).options(
        joinedload(Reservation.guest), joinedload(Reservation.resort), joinedload(Reservation.journey)
    ).order_by(Reservation.id.desc())).all()
    return [{
        "id":r.id,"external_id":r.external_id,"check_in":r.check_in,"check_out":r.check_out,
        "status":r.status,"source":r.source,"guest_name":r.guest.full_name,
        "resort_name":r.resort.name,"journey_status":r.journey.status if r.journey else None,
    } for r in rows]
