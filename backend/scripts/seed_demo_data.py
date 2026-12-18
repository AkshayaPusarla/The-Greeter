"""Seed a realistic, fictional, interconnected demo dataset for The Greeter.

Run from the backend directory:
    python -m scripts.seed_demo_data

The script is idempotent: it skips seeding when DEMO-GTR- reservations already exist.
It never contacts guests or partners and creates no real bookings.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

# Support both "python -m scripts.seed_demo_data" from backend and direct execution.
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base, SessionLocal, engine
from app.models import Guest, Resort, Reservation, ReservationEvent, GuestJourney
from app.routing_models import ResortRegistryEntry, RouteDecisionLog
from app.outreach_models import CommunicationPreference, OutreachMessage, CommunicationAudit
from app.response_models import GuestResponse
from app.partner_models import PartnerRequest, PartnerDeskDecision
from app.journey_models import JourneyStatusEvent

Base.metadata.create_all(bind=engine)

NOW = datetime.now(timezone.utc)
DEMO_PREFIX = "DEMO-GTR-"

RESORTS = [
    {"external_id": "DEMO-GTR-RES-001", "name": "Palm Bay Resort", "timezone": "America/Los_Angeles", "partner": "Coastal Dunes Golf Club", "route": "phone", "method": "phone", "contact": "+1-555-0101", "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], "open": "06:00", "close": "18:00"},
    {"external_id": "DEMO-GTR-RES-002", "name": "Silver Ridge Retreat", "timezone": "America/Denver", "partner": "Silver Ridge Golf Links", "route": "email", "method": "email", "contact": "desk@silverridge.example.test", "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], "open": "06:30", "close": "17:30"},
    {"external_id": "DEMO-GTR-RES-003", "name": "Azure Coast Hotel", "timezone": "America/New_York", "partner": "Azure Coast Golf & Country Club", "route": "partner_online", "method": "url", "contact": "https://demo.example.test/azure-coast", "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], "open": "06:00", "close": "19:00"},
    {"external_id": "DEMO-GTR-RES-004", "name": "Cedar Valley Lodge", "timezone": "America/Chicago", "partner": "Cedar Valley Golf Course", "route": "request_form", "method": "url", "contact": "https://demo.example.test/cedar-valley/request", "days": ["Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], "open": "07:00", "close": "17:00"},
    {"external_id": "DEMO-GTR-RES-005", "name": "Coral Sands Resort", "timezone": "Pacific/Honolulu", "partner": "Coral Sands Golf Club", "route": "honors_golf", "method": "url", "contact": "https://demo.example.test/coral-sands", "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], "open": "06:00", "close": "18:30"},
    {"external_id": "DEMO-GTR-RES-006", "name": "Highland Pines Estate", "timezone": "Europe/London", "partner": "Highland Pines Golf Society", "route": "member_desk", "method": "desk", "contact": "Member services desk (demo)", "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"], "open": "07:00", "close": "17:00"},
    {"external_id": "DEMO-GTR-RES-007", "name": "Desert Bloom Resort", "timezone": "Asia/Dubai", "partner": "Desert Bloom Championship Course", "route": "ballot", "method": "email", "contact": "ballot@desertbloom.example.test", "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], "open": "05:30", "close": "18:00"},
    {"external_id": "DEMO-GTR-RES-008", "name": "Maple Shore Inn", "timezone": "America/Toronto", "partner": "Maple Shore Public Golf", "route": "walk_up", "method": "desk", "contact": "Golf reception (demo)", "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], "open": "07:00", "close": "16:30"},
    {"external_id": "DEMO-GTR-RES-009", "name": "Willow Creek Hideaway", "timezone": "Australia/Sydney", "partner": "Willow Creek Golf Club", "route": "no_route", "method": None, "contact": None, "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], "open": None, "close": None},
]

GUESTS = [
    ("James Anderson", "james.anderson@example.test", "+1-555-1001"),
    ("Sophia Martinez", "sophia.martinez@example.test", "+1-555-1002"),
    ("Liam Johnson", "liam.johnson@example.test", "+1-555-1003"),
    ("Olivia Brown", "olivia.brown@example.test", "+1-555-1004"),
    ("Noah Williams", "noah.williams@example.test", "+1-555-1005"),
    ("Ava Davis", "ava.davis@example.test", "+1-555-1006"),
    ("Ethan Wilson", "ethan.wilson@example.test", "+1-555-1007"),
    ("Isabella Moore", "isabella.moore@example.test", "+1-555-1008"),
    ("Mason Taylor", "mason.taylor@example.test", "+1-555-1009"),
    ("Mia Thomas", "mia.thomas@example.test", "+1-555-1010"),
    ("Lucas Garcia", "lucas.garcia@example.test", "+1-555-1011"),
    ("Amelia Robinson", "amelia.robinson@example.test", "+1-555-1012"),
    ("Elijah Clark", "elijah.clark@example.test", "+1-555-1013"),
    ("Charlotte Lewis", "charlotte.lewis@example.test", "+1-555-1014"),
    ("Logan Lee", "logan.lee@example.test", "+1-555-1015"),
    ("Harper Walker", "harper.walker@example.test", "+1-555-1016"),
    ("Aiden Hall", "aiden.hall@example.test", "+1-555-1017"),
    ("Evelyn Allen", "evelyn.allen@example.test", "+1-555-1018"),
    ("Benjamin Young", "benjamin.young@example.test", "+1-555-1019"),
    ("Grace King", "grace.king@example.test", "+1-555-1020"),
]

# Twenty deliberately varied workflow states make the dashboard and queue useful.
JOURNEY_CASES = [
    ("experience_confirmed", "outcome_communicated", "phone", "email", "confirm"),
    ("experience_confirmed", "communicate_partner_confirmed_outcome", "email", "email", "confirm"),
    ("experience_confirmed", "outcome_communicated", "phone", "sms", "confirm"),
    ("experience_confirmed", "communicate_partner_confirmed_outcome", "request_form", "email", "confirm"),
    ("experience_declined", "communicate_partner_decline", "phone", "email", "decline"),
    ("experience_declined", "communicate_guest_rejected_alternate", "email", "sms", "decline"),
    ("reservation_cancelled", "close_cancelled_journey", "email", None, None),
    ("awaiting_partner", "await_partner_desk_decision", "email", "email", "pending"),
    ("no_route", "operator_review_alternative_process", "no_route", None, None),
    ("awaiting_guest_response", "await_guest_reply", "partner_online", "email", None),
    ("awaiting_guest_response", "await_guest_reply", "request_form", "sms", None),
    ("awaiting_guest_response", "await_guest_reply", "honors_golf", "email", None),
    ("ready_for_routing", "prepare_partner_request_for_human_review", "member_desk", "email", None),
    ("ready_for_routing", "prepare_partner_request_for_human_review", "walk_up", "sms", None),
    ("ready_for_routing", "prepare_partner_request_for_human_review", "phone", "email", None),
    ("needs_guest_details", "request_missing_guest_details", "email", "email", None),
    ("needs_guest_details", "request_missing_guest_details", "phone", "sms", None),
    ("needs_guest_details", "request_missing_guest_details", "request_form", "email", None),
    ("needs_registry_review", "operator_verify_resort_registry", "no_route", None, None),
    ("partner_alternate_offered", "ask_guest_to_accept_alternate", "email", "email", "alternate"),
]

def dump(value):
    return json.dumps(value, separators=(",", ":"), default=str)

def seed():
    with SessionLocal() as db:
        existing = db.query(Reservation).filter(Reservation.external_id.like(f"{DEMO_PREFIX}%")).count()
        if existing:
            print(f"Demo data already exists ({existing} demo reservations). No changes made.")
            return

        resort_rows = {}
        for item in RESORTS:
            resort = Resort(external_id=item["external_id"], name=item["name"], timezone=item["timezone"])
            db.add(resort)
            resort_rows[item["external_id"]] = resort
        db.flush()

        for index, item in enumerate(RESORTS):
            verified = False  # Research classifications and partner route details are unconfirmed in the handbook appendix.
            db.add(ResortRegistryEntry(
                resort_external_id=item["external_id"], resort_name=item["name"],
                partner_name=item["partner"], timezone=item["timezone"], route_type=item["route"],
                relationship_status="unconfirmed",
                relationship_evidence="No commercial agreement evidence recorded; fictional demo pairing only.",
                contact_method=item["method"], contact_value=item["contact"],
                operating_days=dump(item["days"]), opening_time=item["open"], closing_time=item["close"],
                required_fields=dump(["preferred_day", "preferred_time", "player_count"]),
                eligibility_rules=dump({"min_players": 1, "max_players": 4}),
                language="en", active=True, verified=verified,
                verification_notes="Unverified fictional demo configuration. Confirm the partner relationship, route and contact details before operational use.",
                verified_at=(NOW - timedelta(days=30-index)) if verified else None,
            ))

        for index, guest_data in enumerate(GUESTS):
            guest = Guest(full_name=guest_data[0], email=guest_data[1], phone=guest_data[2])
            db.add(guest)
            db.flush()

            # Keep each seeded journey's route aligned with the registry route it exercises.
            # Desk-decision demo cases use desk-task routes; link/ballot/walk-up cases
            # remain separate informational/guest-facing route examples.
            case = JOURNEY_CASES[index]
            journey_status, next_action, route_type, channel, partner_outcome = case
            resort_index = next((i for i, item in enumerate(RESORTS) if item["route"] == route_type), len(RESORTS) - 1)
            resort_data = RESORTS[resort_index]
            resort = resort_rows[resort_data["external_id"]]
            stay_start = (NOW.date() + timedelta(days=45 + index * 2))
            stay_end = stay_start + timedelta(days=3)
            reservation_id = f"{DEMO_PREFIX}RSV-{index+1:04d}"
            event_id = f"{DEMO_PREFIX}EVT-{index+1:04d}"
            reservation = Reservation(
                external_id=reservation_id, guest=guest, resort=resort,
                check_in=stay_start.isoformat(), check_out=stay_end.isoformat(),
                status="cancelled" if journey_status == "reservation_cancelled" else "confirmed",
                source="demo_seed",
                updated_at=NOW - timedelta(days=20-index),
            )
            db.add(reservation)
            db.flush()

            player_count = None if journey_status == "needs_guest_details" else (2 + index % 3)
            preferred_day = None if journey_status == "needs_guest_details" else ["Friday", "Saturday", "Sunday"][index % 3]
            preferred_time = None if journey_status == "needs_guest_details" else ["08:00", "09:30", "13:00"][index % 3]
            guest_details = {
                "player_count": player_count, "preferred_day": preferred_day,
                "preferred_time": preferred_time, "handicap": "18",
                "guest_is_member": index % 5 == 0,
                "guest_preferences": ["morning tee time"] if index % 2 == 0 else ["rental clubs"],
                "experience_type": "golf",
            }
            route_data = {
                "resort_external_id": resort.external_id, "resort_name": resort.name,
                "decision": ("needs_registry_review" if journey_status == "needs_registry_review" else "no_route") if route_type == "no_route" else "route_selected",
                "route_type": None if route_type == "no_route" else route_type,
                "partner_name": None if route_type == "no_route" else resort_data["partner"],
                "required_fields": ["preferred_day", "preferred_time", "player_count"],
                "missing_fields": ["preferred_day", "preferred_time", "player_count"] if player_count is None else [],
                "reason": "Fictional seeded route snapshot for UI demonstration.",
                "verified": route_type != "no_route",
            }
            journey = GuestJourney(
                reservation=reservation, status=journey_status, experience_type="golf",
                next_action=next_action,
                missing_fields=dump(route_data["missing_fields"]),
                guest_details=dump(guest_details),
                reservation_evidence=dump({
                    "event_id": event_id, "event_type": "reservation.created",
                    "source": "demo_seed", "reservation_external_id": reservation_id,
                    "stay": {"check_in": stay_start.isoformat(), "check_out": stay_end.isoformat()},
                }),
                route_decision=dump(route_data),
                last_event_id=event_id,
                created_at=NOW - timedelta(days=20-index),
                updated_at=NOW - timedelta(days=2 + index % 10),
            )
            db.add(journey)
            db.flush()

            db.add(ReservationEvent(
                event_id=event_id, reservation_external_id=reservation_id,
                event_type="reservation.created",
                payload=dump({"demo": True, "reservation_external_id": reservation_id, "guest": guest.full_name}),
                processing_status="processed", received_at=NOW - timedelta(days=20-index),
            ))
            db.add(JourneyStatusEvent(
                journey_id=journey.id, previous_status=None, new_status=journey_status,
                note="Initial fictional demo journey state.",
                created_at=NOW - timedelta(days=20-index),
            ))

            # Consent varies deliberately; stopped journeys remain globally suppressed.
            stopped = index == 5
            email_allowed = channel == "email" and not stopped
            sms_allowed = channel == "sms" and not stopped
            db.add(CommunicationPreference(
                journey_id=journey.id, email_allowed=email_allowed, sms_allowed=sms_allowed,
                preferred_channel=channel if not stopped else None,
                stopped=stopped, stop_reason="Guest requested STOP (demo)" if stopped else None,
            ))

            sent_message = None
            if channel and not stopped and index not in (15, 16, 17):
                sent_message = OutreachMessage(
                    journey_id=journey.id, channel=channel, touch_number=1,
                    message_type="final_outcome" if partner_outcome in ("confirm", "decline") else "initial",
                    subject=f"Your golf experience at {resort.name}" if channel == "email" else None,
                    body=(
                        f"Hello {guest.full_name.split()[0]}, this is a simulated demo message about your golf experience at {resort.name}. "
                        "No real message has been sent."
                    ),
                    status="simulated_sent" if journey_status in ("experience_confirmed", "experience_declined", "awaiting_guest_response") else "draft",
                    approved_by="Demo Operator" if journey_status in ("experience_confirmed", "experience_declined", "awaiting_guest_response") else None,
                    approved_at=NOW - timedelta(days=12-index) if journey_status in ("experience_confirmed", "experience_declined", "awaiting_guest_response") else None,
                    simulated_sent_at=NOW - timedelta(days=11-index) if journey_status in ("experience_confirmed", "experience_declined", "awaiting_guest_response") else None,
                    created_at=NOW - timedelta(days=13-index),
                )
                db.add(sent_message)
                db.flush()
                db.add(CommunicationAudit(
                    journey_id=journey.id, message_id=sent_message.id,
                    action="simulated_send" if sent_message.status == "simulated_sent" else "draft_created",
                    actor="Demo Operator", details=dump({"demo": True, "simulation_only": True}),
                    created_at=sent_message.simulated_sent_at or sent_message.created_at,
                ))

            if sent_message and sent_message.status == "simulated_sent" and index in (0, 1, 2, 3, 7, 8, 9, 10, 11):
                response_texts = [
                    "Saturday morning around 8 AM for 2 players, please.",
                    "Friday at 9:30 AM, two players. We would prefer a cart.",
                    "Sunday at 1 PM for 3 players.",
                    "Saturday at 8 AM for 4 players, thank you.",
                    "Could you check availability for Friday morning?",
                    "Saturday at 10 AM for 2 players.",
                    "Interested, Friday at 8 AM for 2 players.",
                    "Sunday at 9 AM for 3 players.",
                    "Friday afternoon for 2 players, please.",
                ]
                response = GuestResponse(
                    external_response_id=f"{DEMO_PREFIX}RESP-{index+1:04d}",
                    journey_id=journey.id, channel=sent_message.channel,
                    source_message_id=sent_message.id, raw_text=response_texts[index % len(response_texts)],
                    intent="providing_details" if index not in (7, 8) else "interested",
                    extracted_details=dump({"preferred_day": preferred_day, "preferred_time": preferred_time, "player_count": player_count}),
                    missing_fields="[]", requires_operator_review=False,
                    created_at=NOW - timedelta(days=10-index),
                )
                db.add(response)
                db.add(CommunicationAudit(
                    journey_id=journey.id, message_id=sent_message.id,
                    action="guest_response_received", actor="simulated_guest",
                    details=dump({"demo": True, "external_response_id": response.external_response_id}),
                    created_at=response.created_at,
                ))

            # Partner requests exist only for journeys that have reached the desk stage or later.
            if partner_outcome is not None:
                request_status = {
                    "confirm": "confirmed", "decline": "declined",
                    "pending": "simulated_submitted", "alternate": "alternate_offered",
                }[partner_outcome]
                request = PartnerRequest(
                    journey_id=journey.id, route_type=route_type,
                    partner_name=resort_data["partner"],
                    contact_method=resort_data["method"], contact_value=resort_data["contact"],
                    request_payload=dump({
                        "demo": True, "guest_name": guest.full_name, "resort_name": resort.name,
                        "experience_type": "golf", "check_in": stay_start.isoformat(),
                        "check_out": stay_end.isoformat(), "preferred_day": preferred_day,
                        "preferred_time": preferred_time, "player_count": player_count,
                        "requested_at": (NOW + timedelta(days=45 + index * 2)).isoformat(),
                        "note": "Fictional partner request for local UI demonstration.",
                    }),
                    status=request_status, approved_by="Demo Operator",
                    approved_at=NOW - timedelta(days=8-index),
                    submission_count=1, submitted_at=NOW - timedelta(days=7-index),
                    created_at=NOW - timedelta(days=9-index),
                    updated_at=NOW - timedelta(days=6-index),
                )
                db.add(request)
                db.flush()
                db.add(CommunicationAudit(
                    journey_id=journey.id, action="partner_request_simulated_submitted",
                    actor="Demo Operator", details=dump({"demo": True, "partner_request_id": request.id}),
                    created_at=request.submitted_at,
                ))
                if partner_outcome in ("confirm", "decline", "alternate"):
                    decision_details = {
                        "demo": True,
                        "tee_time": f"{preferred_time or '09:00'}",
                        "confirmed_amount": 145.00 + (index * 5) if partner_outcome == "confirm" else None,
                        "currency": "USD" if partner_outcome == "confirm" else None,
                        "message": "Fictional partner desk response; no real tee time has been booked.",
                    }
                    if partner_outcome == "alternate":
                        decision_details = {
                            "demo": True, "alternate_day": "Sunday",
                            "alternate_time": "10:30", "player_count": player_count,
                            "message": "Fictional alternate tee time for guest review.",
                        }
                    decision = PartnerDeskDecision(
                        partner_request_id=request.id, decision=partner_outcome,
                        reference=f"{DEMO_PREFIX}PARTNER-{index+1:04d}",
                        details=dump(decision_details), decided_by="Simulated Partner Desk",
                        created_at=NOW - timedelta(days=5-index),
                    )
                    db.add(decision)
                    db.add(CommunicationAudit(
                        journey_id=journey.id, action=f"partner_desk_{partner_outcome}",
                        actor="Simulated Partner Desk",
                        details=dump({"demo": True, "reference": decision.reference}),
                        created_at=decision.created_at,
                    ))

        db.commit()
        print("The Greeter fictional demo dataset created successfully.")
        print(f"Resorts: {len(RESORTS)} | Resort registry entries: {len(RESORTS)}")
        print(f"Guests: {len(GUESTS)} | Reservations: {len(GUESTS)} | Journeys: {len(GUESTS)}")
        print("Includes communication preferences, simulated outreach/replies, partner requests and desk decisions.")
        print("All names, contact details, partner records and outcomes are fictional demo data.")

if __name__ == "__main__":
    seed()
