import json
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import GuestJourney
from .outreach_models import CommunicationPreference, OutreachMessage, CommunicationAudit
from .partner_models import PartnerRequest, PartnerDeskDecision

class OutreachRuleError(Exception):
    pass

def _audit(db, journey_id, action, actor="system", message_id=None, details=None):
    db.add(CommunicationAudit(journey_id=journey_id, message_id=message_id, action=action,
                              actor=actor, details=json.dumps(details or {})))

def _journey(db, journey_id):
    return db.scalar(select(GuestJourney).where(GuestJourney.id == journey_id))

def _preference(db, journey_id, create=False):
    pref = db.scalar(select(CommunicationPreference).where(CommunicationPreference.journey_id == journey_id))
    if pref is None and create:
        pref = CommunicationPreference(journey_id=journey_id)
        db.add(pref)
        db.flush()
    return pref

def serialize_preference(pref):
    return {"journey_id": pref.journey_id, "email_allowed": pref.email_allowed,
            "sms_allowed": pref.sms_allowed, "preferred_channel": pref.preferred_channel,
            "stopped": pref.stopped, "stop_reason": pref.stop_reason}

def serialize_message(message):
    return {"id": message.id, "journey_id": message.journey_id, "channel": message.channel,
            "touch_number": message.touch_number, "message_type": message.message_type,
            "subject": message.subject, "body": message.body, "status": message.status,
            "approved_by": message.approved_by, "approved_at": message.approved_at,
            "simulated_sent_at": message.simulated_sent_at, "created_at": message.created_at}

def get_preferences(db: Session, journey_id: int):
    if _journey(db, journey_id) is None:
        return None
    pref = _preference(db, journey_id, create=True)
    db.commit()
    return serialize_preference(pref)

def update_preferences(db: Session, journey_id: int, payload):
    if _journey(db, journey_id) is None:
        return None
    pref = _preference(db, journey_id, create=True)
    if pref.stopped:
        raise OutreachRuleError("Communication is globally stopped for this journey; preferences cannot re-enable it.")
    if payload.preferred_channel and not getattr(payload, f"{payload.preferred_channel}_allowed"):
        raise OutreachRuleError("The preferred channel must be permitted.")
    pref.email_allowed = payload.email_allowed
    pref.sms_allowed = payload.sms_allowed
    pref.preferred_channel = payload.preferred_channel
    _audit(db, journey_id, "preferences_updated", details=serialize_preference(pref))
    db.commit()
    return serialize_preference(pref)

def draft_outreach(db: Session, journey_id: int, payload):
    journey = _journey(db, journey_id)
    if journey is None:
        return None
    pref = _preference(db, journey_id, create=True)
    channel = payload.channel
    if pref.stopped:
        raise OutreachRuleError("Global STOP is active; no outreach can be drafted.")
    if pref.preferred_channel and pref.preferred_channel != channel:
        raise OutreachRuleError(f"The guest's preferred channel is {pref.preferred_channel.upper()}.")
    if not getattr(pref, f"{channel}_allowed"):
        raise OutreachRuleError(f"{channel.upper()} permission has not been granted.")
    if journey.status in ("reservation_cancelled", "closed", "experience_confirmed", "experience_declined"):
        raise OutreachRuleError("This journey is not eligible for guest outreach.")
    messages = db.scalars(select(OutreachMessage).where(OutreachMessage.journey_id == journey_id)
                          .order_by(OutreachMessage.touch_number)).all()
    if any(m.status in ("draft", "approved") for m in messages):
        raise OutreachRuleError("Resolve the existing draft or approved message before creating another.")
    if len(messages) >= 3:
        raise OutreachRuleError("The maximum of three guest outreach touches has been reached.")
    if payload.message_type == "follow_up":
        if len(messages) == 0 or any(m.message_type == "follow_up" for m in messages):
            raise OutreachRuleError("Only one follow-up is allowed, and only after an earlier touch.")
    elif len(messages) > 0:
        raise OutreachRuleError("An initial message has already been created.")
    if any(m.channel != channel for m in messages):
        raise OutreachRuleError("A journey must use one communication channel; mixed-channel outreach is blocked.")
    details = json.loads(journey.guest_details or "{}")
    guest = journey.reservation.guest
    resort = journey.reservation.resort
    name = details.get("guest_name") or guest.full_name
    resort_name = resort.name
    if payload.message_type == "follow_up":
        body = (f"Hello {name}, just following up on your golf experience request at {resort_name}. "
                "If you would still like us to explore options, please share your preferred day and time.")
    else:
        body = (f"Hello {name}, thank you for choosing {resort_name}. "
                "We would be happy to help coordinate a golf experience during your stay. "
                "Please reply with your preferred day, time and number of players, and our team will review the options.")
    subject = f"Your golf experience at {resort_name}" if channel == "email" else None
    message = OutreachMessage(journey_id=journey_id, channel=channel,
        touch_number=len(messages) + 1, message_type=payload.message_type,
        subject=subject, body=body, status="draft")
    db.add(message)
    db.flush()
    _audit(db, journey_id, "draft_created", message_id=message.id,
           details={"channel": channel, "message_type": payload.message_type, "generator": "safe_template"})
    db.commit()
    db.refresh(message)
    return serialize_message(message)


def draft_final_outcome(db: Session, journey_id: int, payload):
    journey = _journey(db, journey_id)
    if journey is None:
        return None
    if journey.status not in ("experience_confirmed", "experience_declined"):
        raise OutreachRuleError("A final outcome can only be communicated after a partner confirmation or decline.")
    pref = _preference(db, journey_id, create=True)
    channel = payload.channel
    if pref.stopped:
        raise OutreachRuleError("Global STOP is active; no outreach can be drafted.")
    if pref.preferred_channel and pref.preferred_channel != channel:
        raise OutreachRuleError(f"The guest's preferred channel is {pref.preferred_channel.upper()}.")
    if not getattr(pref, f"{channel}_allowed"):
        raise OutreachRuleError(f"{channel.upper()} permission has not been granted.")
    messages = db.scalars(select(OutreachMessage).where(
        OutreachMessage.journey_id == journey_id
    ).order_by(OutreachMessage.touch_number)).all()
    if any(m.message_type == "final_outcome" for m in messages):
        raise OutreachRuleError("A final outcome message has already been created for this journey.")
    if any(m.status in ("draft", "approved") for m in messages):
        raise OutreachRuleError("Resolve the existing draft or approved message before creating the final outcome.")
    if len(messages) >= 3:
        raise OutreachRuleError("The maximum of three guest outreach touches has been reached.")
    if any(m.channel != channel for m in messages):
        raise OutreachRuleError("A journey must use one communication channel; mixed-channel outreach is blocked.")

    request = db.scalar(select(PartnerRequest).where(
        PartnerRequest.journey_id == journey_id
    ).order_by(PartnerRequest.created_at.desc(), PartnerRequest.id.desc()))
    if request is None:
        raise OutreachRuleError("No partner request is available to support the final outcome.")
    latest_decision = db.scalar(select(PartnerDeskDecision).where(
        PartnerDeskDecision.partner_request_id == request.id
    ).order_by(PartnerDeskDecision.created_at.desc(), PartnerDeskDecision.id.desc()))
    if latest_decision is None:
        raise OutreachRuleError("A recorded partner desk decision is required before communicating an outcome.")

    details = json.loads(latest_decision.details or "{}")
    guest = journey.reservation.guest
    resort = journey.reservation.resort
    name = guest.full_name
    if journey.status == "experience_confirmed":
        if request.status != "confirmed" or latest_decision.decision != "confirm":
            raise OutreachRuleError("A confirmed guest outcome requires the latest partner decision to be confirm.")
        reference = latest_decision.reference or "not provided"
        time_value = details.get("tee_time") or details.get("time")
        date_value = details.get("date") or details.get("day")
        specifics = []
        if date_value:
            specifics.append(str(date_value))
        if time_value:
            specifics.append(str(time_value))
        slot = f" for {', '.join(specifics)}" if specifics else ""
        body = (f"Hello {name}, your golf experience at {resort.name} has been confirmed{slot}. "
                f"Partner reference: {reference}. Please contact the resort team if you need any assistance.")
        subject = f"Your golf experience is confirmed at {resort.name}" if channel == "email" else None
    else:
        if request.status not in ("declined", "alternate_rejected"):
            raise OutreachRuleError("A declined guest outcome requires a partner decline or rejected alternate.")
        body = (f"Hello {name}, thank you for your interest in a golf experience during your stay at {resort.name}. "
                "Unfortunately, we could not confirm the requested experience. No booking has been made. "
                "Please contact the resort team if you would like assistance with other options.")
        subject = f"Update on your golf experience at {resort.name}" if channel == "email" else None

    message = OutreachMessage(journey_id=journey_id, channel=channel,
        touch_number=len(messages) + 1, message_type="final_outcome",
        subject=subject, body=body, status="draft")
    db.add(message)
    db.flush()
    _audit(db, journey_id, "final_outcome_draft_created", message_id=message.id,
        details={"channel": channel, "partner_request_id": request.id,
                 "partner_decision": latest_decision.decision, "generator": "deterministic_template"})
    db.commit()
    db.refresh(message)
    return serialize_message(message)

def edit_outreach(db: Session, message_id: int, payload):
    message = db.get(OutreachMessage, message_id)
    if message is None:
        return None
    if message.status != "draft":
        raise OutreachRuleError("Only a draft can be edited.")
    message.body = payload.body
    if payload.subject is not None:
        message.subject = payload.subject
    _audit(db, message.journey_id, "draft_edited", message_id=message.id)
    db.commit()
    db.refresh(message)
    return serialize_message(message)

def approve_outreach(db: Session, message_id: int, payload):
    message = db.get(OutreachMessage, message_id)
    if message is None:
        return None
    if message.status != "draft":
        raise OutreachRuleError("Only a draft can be approved.")
    pref = _preference(db, message.journey_id)
    if pref is None or pref.stopped or not getattr(pref, f"{message.channel}_allowed"):
        raise OutreachRuleError("Permission is missing or STOP is active; approval is blocked.")
    message.status = "approved"
    message.approved_by = payload.approved_by
    message.approved_at = datetime.now(timezone.utc)
    _audit(db, message.journey_id, "message_approved", actor=payload.approved_by, message_id=message.id)
    db.commit()
    db.refresh(message)
    return serialize_message(message)

def simulate_send(db: Session, message_id: int):
    message = db.get(OutreachMessage, message_id)
    if message is None:
        return None
    if message.status != "approved":
        raise OutreachRuleError("Only a human-approved message can be simulated as sent.")
    pref = _preference(db, message.journey_id)
    if pref is None or pref.stopped or not getattr(pref, f"{message.channel}_allowed"):
        raise OutreachRuleError("Permission is missing or STOP is active; simulated send is blocked.")
    message.status = "simulated_sent"
    message.simulated_sent_at = datetime.now(timezone.utc)
    if message.message_type == "final_outcome":
        journey = _journey(db, message.journey_id)
        journey.next_action = "outcome_communicated"
    _audit(db, message.journey_id, "simulated_send", message_id=message.id,
           details={"channel": message.channel, "simulation_only": True,
                    "message_type": message.message_type})
    db.commit()
    db.refresh(message)
    return serialize_message(message)

def stop_communications(db: Session, journey_id: int, reason="guest_requested_stop"):
    if _journey(db, journey_id) is None:
        return None
    pref = _preference(db, journey_id, create=True)
    pref.stopped = True
    pref.stop_reason = reason
    pref.email_allowed = False
    pref.sms_allowed = False
    pref.preferred_channel = None
    _audit(db, journey_id, "global_stop", details={"reason": reason})
    db.commit()
    return serialize_preference(pref)

def list_outreach(db: Session, journey_id: int):
    if _journey(db, journey_id) is None:
        return None
    rows = db.scalars(select(OutreachMessage).where(OutreachMessage.journey_id == journey_id)
                      .order_by(OutreachMessage.touch_number)).all()
    return [serialize_message(row) for row in rows]


def list_communication_audit(db: Session, journey_id: int):
    if _journey(db, journey_id) is None:
        return None
    rows = db.scalars(select(CommunicationAudit).where(CommunicationAudit.journey_id == journey_id)
                      .order_by(CommunicationAudit.created_at, CommunicationAudit.id)).all()
    return [{
        "id": row.id, "journey_id": row.journey_id, "message_id": row.message_id,
        "action": row.action, "actor": row.actor, "details": json.loads(row.details or "{}"),
        "created_at": row.created_at
    } for row in rows]
