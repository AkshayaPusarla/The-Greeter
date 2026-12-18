import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import GuestJourney
from .routing_models import ResortRegistryEntry
from .partner_models import PartnerRequest, PartnerDeskDecision
from .outreach_models import CommunicationAudit

class PartnerWorkflowError(Exception):
    pass

def _journey(db, journey_id):
    return db.scalar(select(GuestJourney).where(GuestJourney.id == journey_id))

def _serialize(row):
    return {"id": row.id, "journey_id": row.journey_id, "route_type": row.route_type,
        "partner_name": row.partner_name, "contact_method": row.contact_method,
        "contact_value": row.contact_value, "request_payload": json.loads(row.request_payload or "{}"),
        "status": row.status, "approved_by": row.approved_by, "approved_at": row.approved_at,
        "submission_count": row.submission_count, "submitted_at": row.submitted_at,
        "created_at": row.created_at, "updated_at": row.updated_at}

def _audit(db, journey_id, request_id, action, actor, details=None):
    db.add(CommunicationAudit(journey_id=journey_id, action=action, actor=actor,
        details=json.dumps({"partner_request_id": request_id, **(details or {})})))

def create_partner_request(db: Session, journey_id: int, payload):
    journey = _journey(db, journey_id)
    if journey is None: return None
    if journey.status != "ready_for_routing" or not journey.route_decision:
        raise PartnerWorkflowError("The journey must have a completed route decision before a partner request can be prepared.")
    route = json.loads(journey.route_decision)
    if route.get("decision") != "route_selected" or route.get("missing_fields"):
        raise PartnerWorkflowError("A verified, eligible route with all required guest details is required.")
    if not route.get("verified"):
        raise PartnerWorkflowError("The partner route is not verified.")
    registry = db.scalar(select(ResortRegistryEntry).where(
        ResortRegistryEntry.resort_external_id == journey.reservation.resort.external_id))
    if registry is None or registry.relationship_status != "active" or not (registry.relationship_evidence or "").strip():
        raise PartnerWorkflowError("The resort/golf-partner commercial relationship is not confirmed with recorded evidence.")
    desk_task_routes = {"request_form", "phone", "email", "member_desk"}
    if route.get("route_type") not in desk_task_routes:
        raise PartnerWorkflowError(
            "This route does not create a partner desk request. Link routes, ballots and walk-up are handled through their own guest-facing or informational paths."
        )
    if db.scalar(select(PartnerRequest).where(PartnerRequest.journey_id == journey_id,
        PartnerRequest.status.notin_(["declined", "confirmed"]))):
        raise PartnerWorkflowError("An active partner request already exists for this journey.")
    if not registry.active or not registry.verified or registry.route_type != route.get("route_type"):
        raise PartnerWorkflowError("The verified resort registry no longer matches the journey route.")
    details = json.loads(journey.guest_details or "{}")
    guest = journey.reservation.guest
    request_data = {
        "guest_name": guest.full_name, "guest_email": guest.email, "guest_phone": guest.phone,
        "resort_name": journey.reservation.resort.name,
        "reservation_id": journey.reservation.external_id,
        "check_in": journey.reservation.check_in, "check_out": journey.reservation.check_out,
        "experience_type": journey.experience_type,
        "preferred_day": details.get("preferred_day"), "preferred_time": details.get("preferred_time"),
        "player_count": details.get("player_count"), "handicap": details.get("handicap"),
        "guest_is_member": details.get("guest_is_member", False),
        "requested_at": payload.requested_at.isoformat(), "operator_notes": payload.operator_notes,
    }
    row = PartnerRequest(journey_id=journey_id, route_type=registry.route_type,
        partner_name=registry.partner_name, contact_method=registry.contact_method,
        contact_value=registry.contact_value, request_payload=json.dumps(request_data), status="draft")
    db.add(row); db.flush()
    _audit(db, journey_id, row.id, "partner_request_drafted", "system", {"route_type": row.route_type})
    journey.next_action = "operator_review_partner_request"
    db.commit(); db.refresh(row)
    return _serialize(row)

def get_partner_request(db, request_id):
    row = db.get(PartnerRequest, request_id)
    return _serialize(row) if row else None

def list_partner_requests(db, journey_id):
    if _journey(db, journey_id) is None: return None
    rows = db.scalars(select(PartnerRequest).where(PartnerRequest.journey_id == journey_id)
        .order_by(PartnerRequest.created_at, PartnerRequest.id)).all()
    return [_serialize(row) for row in rows]

def approve_partner_request(db, request_id, payload):
    row = db.get(PartnerRequest, request_id)
    if row is None: return None
    if row.status != "draft": raise PartnerWorkflowError("Only a draft partner request can be approved.")
    row.status = "approved"; row.approved_by = payload.approved_by
    row.approved_at = datetime.now(timezone.utc)
    _audit(db, row.journey_id, row.id, "partner_request_approved", payload.approved_by)
    db.commit(); db.refresh(row)
    return _serialize(row)

def simulate_partner_submission(db, request_id):
    row = db.get(PartnerRequest, request_id)
    if row is None: return None
    if row.status not in ("approved", "alternate_accepted"):
        raise PartnerWorkflowError("Only an approved request or guest-accepted alternate can be submitted.")
    if row.status == "approved" and row.submission_count > 0:
        raise PartnerWorkflowError("This request has already been submitted.")
    row.status = "simulated_submitted"; row.submission_count += 1
    row.submitted_at = datetime.now(timezone.utc)
    journey = _journey(db, row.journey_id)
    journey.status = "awaiting_partner"; journey.next_action = "await_partner_desk_decision"
    _audit(db, row.journey_id, row.id, "partner_request_simulated_submitted", "operator",
        {"submission_count": row.submission_count, "simulation_only": True})
    db.commit(); db.refresh(row)
    return _serialize(row)

def record_partner_decision(db, request_id, payload):
    row = db.get(PartnerRequest, request_id)
    if row is None: return None
    if row.status != "simulated_submitted":
        raise PartnerWorkflowError("A partner desk decision can only be recorded after simulated submission.")
    if payload.decision == "alternate" and not payload.details:
        raise PartnerWorkflowError("An alternate decision must include the proposed alternative details.")
    decision = PartnerDeskDecision(partner_request_id=row.id, decision=payload.decision,
        reference=payload.reference, details=json.dumps(payload.details), decided_by=payload.decided_by)
    db.add(decision)
    journey = _journey(db, row.journey_id)
    if payload.decision == "confirm":
        row.status = "confirmed"; journey.status = "experience_confirmed"
        journey.next_action = "communicate_partner_confirmed_outcome"
    elif payload.decision == "alternate":
        row.status = "alternate_offered"; journey.status = "partner_alternate_offered"
        journey.next_action = "ask_guest_to_accept_alternate"
    else:
        row.status = "declined"; journey.status = "experience_declined"
        journey.next_action = "communicate_partner_decline"
    _audit(db, row.journey_id, row.id, "partner_desk_decision", payload.decided_by,
        {"decision": payload.decision, "reference": payload.reference, "details": payload.details})
    db.commit(); db.refresh(row)
    return _serialize(row)

def respond_to_alternate(db, request_id, payload):
    row = db.get(PartnerRequest, request_id)
    if row is None: return None
    if row.status != "alternate_offered":
        raise PartnerWorkflowError("There is no pending alternate offer for this request.")
    journey = _journey(db, row.journey_id)
    actor = payload.responded_by
    if payload.accepted:
        row.status = "alternate_accepted"
        journey.status = "ready_for_routing"
        journey.next_action = "operator_review_alternate_and_resubmit"
    else:
        row.status = "alternate_rejected"
        journey.status = "experience_declined"
        journey.next_action = "communicate_guest_rejected_alternate"
    _audit(db, row.journey_id, row.id, "guest_alternate_response", actor,
        {"accepted": payload.accepted})
    db.commit(); db.refresh(row)
    return _serialize(row)

def list_partner_decisions(db, request_id):
    if db.get(PartnerRequest, request_id) is None: return None
    rows = db.scalars(select(PartnerDeskDecision).where(
        PartnerDeskDecision.partner_request_id == request_id
    ).order_by(PartnerDeskDecision.created_at, PartnerDeskDecision.id)).all()
    return [{"id": x.id, "partner_request_id": x.partner_request_id, "decision": x.decision,
        "reference": x.reference, "details": json.loads(x.details or "{}"),
        "decided_by": x.decided_by, "created_at": x.created_at} for x in rows]
