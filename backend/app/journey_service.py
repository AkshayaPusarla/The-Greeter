import json
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from .models import GuestJourney, Reservation
from .journey_schemas import JourneyUpdateIn

def serialize_journey(journey: GuestJourney) -> dict:
    reservation = journey.reservation
    return {
        "id": journey.id, "reservation_id": reservation.id,
        "reservation_external_id": reservation.external_id,
        "guest_name": reservation.guest.full_name, "guest_email": reservation.guest.email,
        "guest_phone": reservation.guest.phone, "resort_external_id": reservation.resort.external_id,
        "resort_name": reservation.resort.name, "check_in": reservation.check_in,
        "check_out": reservation.check_out, "reservation_status": reservation.status,
        "status": journey.status, "experience_type": journey.experience_type,
        "next_action": journey.next_action, "missing_fields": json.loads(journey.missing_fields or "[]"),
        "guest_details": json.loads(journey.guest_details or "{}"),
        "reservation_evidence": json.loads(journey.reservation_evidence or "{}"),
        "route_decision": json.loads(journey.route_decision) if journey.route_decision else None,
        "last_event_id": journey.last_event_id, "created_at": journey.created_at, "updated_at": journey.updated_at,
    }

def _query():
    return select(GuestJourney).options(
        joinedload(GuestJourney.reservation).joinedload(Reservation.guest),
        joinedload(GuestJourney.reservation).joinedload(Reservation.resort),
    )

def list_journeys(db: Session) -> list[dict]:
    rows = db.scalars(_query().order_by(GuestJourney.updated_at.desc())).unique().all()
    return [serialize_journey(row) for row in rows]

def get_journey(db: Session, journey_id: int) -> dict | None:
    row = db.scalar(_query().where(GuestJourney.id == journey_id))
    return serialize_journey(row) if row else None

def update_journey(db: Session, journey_id: int, payload: JourneyUpdateIn) -> dict | None:
    row = db.scalar(_query().where(GuestJourney.id == journey_id))
    if row is None:
        return None
    changes = payload.model_dump(exclude_unset=True)
    for field in ("status", "next_action", "experience_type"):
        if changes.get(field) is not None:
            setattr(row, field, changes[field])
    if changes.get("guest_details") is not None:
        row.guest_details = json.dumps(changes["guest_details"])
    if changes.get("missing_fields") is not None:
        row.missing_fields = json.dumps(changes["missing_fields"])
    db.commit()
    return get_journey(db, journey_id)

 
def resolve_journey_route(db: Session, journey_id: int, payload):
    """Resolve a verified route for a journey and persist the decision; never contacts a partner."""
    from .routing_schemas import RouteResolveIn
    from .routing_service import resolve_route

    row = db.scalar(_query().where(GuestJourney.id == journey_id))
    if row is None:
        return None

    details = json.loads(row.guest_details or "{}")
    raw_player_count = details.get("player_count")
    try:
        player_count = int(raw_player_count) if raw_player_count not in (None, "") else None
    except (TypeError, ValueError):
        player_count = None

    route_request = RouteResolveIn(
        resort_external_id=row.reservation.resort.external_id,
        requested_at=payload.requested_at,
        player_count=player_count,
        guest_is_member=payload.guest_is_member,
        handicap=payload.handicap or details.get("handicap"),
        guest_details=details,
    )
    decision = resolve_route(db, route_request)
    row.route_decision = json.dumps(decision)
    row.missing_fields = json.dumps(decision.get("missing_fields", []))

    if decision["decision"] == "route_selected":
        if decision.get("missing_fields"):
            row.status = "needs_guest_details"
            row.next_action = "request_missing_guest_details"
        else:
            row.status = "ready_for_routing"
            row.next_action = "prepare_partner_request_for_human_review"
    elif decision["decision"] == "needs_registry_review":
        row.status = "needs_registry_review"
        row.next_action = "operator_verify_resort_registry"
    elif decision["decision"] == "needs_guest_details":
        row.status = "needs_guest_details"
        row.next_action = "request_missing_guest_details"
    elif decision["decision"] == "outside_operating_hours":
        row.status = "outside_operating_hours"
        row.next_action = "request_another_time_or_review_hours"
    elif decision["decision"] == "ineligible":
        row.status = "ineligible"
        row.next_action = "inform_operator_guest_is_ineligible"
    else:
        row.status = "no_route"
        row.next_action = "operator_review_alternative_process"

    db.commit()
    return get_journey(db, journey_id)
