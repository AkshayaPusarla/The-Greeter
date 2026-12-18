import json
import re
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .models import GuestJourney
from .outreach_models import OutreachMessage, CommunicationAudit
from .response_models import GuestResponse
from .outreach_service import _preference, stop_communications

class GuestResponseRuleError(Exception):
    pass

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

def interpret_guest_text(value: str) -> dict:
    text = value.strip()
    lower = text.lower()
    if re.search(r"\\b(stop|unsubscribe|opt out|opt-out)\\b", lower):
        return {"intent": "stop", "details": {}, "requires_operator_review": False}
    if re.search(r"\\b(no thanks|not interested|don't want|do not want|cancel|decline)\\b", lower):
        return {"intent": "declined", "details": {}, "requires_operator_review": False}
    details = {}
    day = next((day for day in WEEKDAYS if re.search(rf"\\b{day.lower()}\\b", lower)), None)
    if day:
        details["preferred_day"] = day
    time_match = re.search(r"\\b(\\d{1,2}(?::\\d{2})?\\s?(?:am|pm))\\b", lower)
    if time_match:
        details["preferred_time"] = re.sub(r"\\s+", "", time_match.group(1)).upper()
    player_match = re.search(r"\\b(?:for|party of|players?[: ]*)\\s*(\\d{1,2})\\b|\\b(\\d{1,2})\\s+players?\\b", lower)
    if player_match:
        count = next((group for group in player_match.groups() if group), None)
        if count:
            details["player_count"] = int(count)
    if re.search(r"\\b(yes|yeah|sure|interested|please|sounds good|that works)\\b", lower):
        return {"intent": "interested", "details": details, "requires_operator_review": False}
    if details:
        return {"intent": "providing_details", "details": details, "requires_operator_review": False}
    return {"intent": "ambiguous", "details": {}, "requires_operator_review": True}

def _serialize(row):
    return {"id": row.id, "external_response_id": row.external_response_id,
        "journey_id": row.journey_id, "channel": row.channel,
        "source_message_id": row.source_message_id, "raw_text": row.raw_text,
        "intent": row.intent, "extracted_details": json.loads(row.extracted_details or "{}"),
        "missing_fields": json.loads(row.missing_fields or "[]"),
        "requires_operator_review": row.requires_operator_review, "created_at": row.created_at}

def receive_guest_response(db: Session, journey_id: int, payload):
    journey = db.get(GuestJourney, journey_id)
    if journey is None:
        return None
    if db.scalar(select(GuestResponse).where(GuestResponse.external_response_id == payload.external_response_id)):
        raise GuestResponseRuleError("This guest response has already been processed.")
    if payload.message_id is not None:
        message = db.get(OutreachMessage, payload.message_id)
        if message is None or message.journey_id != journey_id:
            raise GuestResponseRuleError("The source outreach message does not belong to this journey.")
        if message.status != "simulated_sent" or message.channel != payload.channel:
            raise GuestResponseRuleError("A response must reference a simulated-sent message on the same channel.")
    interpretation = interpret_guest_text(payload.text)
    details = json.loads(journey.guest_details or "{}")
    details.update(interpretation["details"])
    missing = []
    if interpretation["intent"] in ("interested", "providing_details"):
        if not details.get("preferred_day"): missing.append("preferred_day")
        if not details.get("preferred_time"): missing.append("preferred_time")
        if not details.get("player_count"): missing.append("player_count")
    if interpretation["intent"] == "stop":
        stop_communications(db, journey_id, reason="guest_reply_stop")
        journey.status = "closed"
        journey.next_action = "communications_stopped_guest_requested"
    elif interpretation["intent"] == "declined":
        journey.status = "experience_declined"
        journey.next_action = "record_guest_decline"
    elif interpretation["intent"] in ("interested", "providing_details"):
        journey.status = "needs_guest_details" if missing else "ready_for_routing"
        journey.next_action = "request_missing_guest_details" if missing else "resolve_partner_route"
    else:
        journey.status = "awaiting_guest_response"
        journey.next_action = "operator_review_ambiguous_guest_response"
    journey.guest_details = json.dumps(details)
    journey.missing_fields = json.dumps(missing)
    row = GuestResponse(external_response_id=payload.external_response_id, journey_id=journey_id,
        channel=payload.channel, source_message_id=payload.message_id, raw_text=payload.text,
        intent=interpretation["intent"], extracted_details=json.dumps(interpretation["details"]),
        missing_fields=json.dumps(missing), requires_operator_review=interpretation["requires_operator_review"])
    db.add(row)
    db.flush()
    db.add(CommunicationAudit(journey_id=journey_id, message_id=payload.message_id,
        action="guest_response_received", actor="simulated_guest",
        details=json.dumps({"response_id": row.id, "intent": row.intent, "channel": row.channel})))
    db.commit()
    db.refresh(row)
    return _serialize(row)

def list_guest_responses(db: Session, journey_id: int):
    if db.get(GuestJourney, journey_id) is None:
        return None
    rows = db.scalars(select(GuestResponse).where(GuestResponse.journey_id == journey_id)
        .order_by(GuestResponse.created_at, GuestResponse.id)).all()
    return [_serialize(row) for row in rows]
