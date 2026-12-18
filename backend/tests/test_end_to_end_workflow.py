import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
client = TestClient(app)


def override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(autouse=True)
def isolated_database():
    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_db
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    if previous is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = previous


def test_complete_guest_journey_from_reservation_to_confirmed_outcome():
    event = {
        "event_id": "e2e-event-001",
        "event_type": "reservation.created",
        "reservation_id": "e2e-stay-001",
        "guest_name": "Grace King",
        "guest_email": "grace@example.test",
        "guest_phone": "+1-555-0101",
        "resort_id": "e2e-willow",
        "resort_name": "Willow Collection Resort",
        "resort_timezone": "America/New_York",
        "check_in": "2026-12-20",
        "check_out": "2026-12-24",
        "source": "e2e_simulator",
    }
    ingested = client.post("/api/v1/reservations/events", json=event)
    assert ingested.status_code == 202
    journey_id = client.get("/api/v1/journeys").json()[0]["id"]

    registry = {
        "resort_external_id": "e2e-willow",
        "resort_name": "Willow Collection Resort",
        "partner_name": "Willow Golf Desk",
        "timezone": "America/New_York",
        "route_type": "request_form",
        "contact_method": "url",
        "contact_value": "https://demo.example.test/willow/request",
        "operating_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        "opening_time": "07:00",
        "closing_time": "18:00",
        "required_fields": ["preferred_day", "preferred_time", "player_count"],
        "eligibility_rules": {"min_players": 1, "max_players": 4},
        "language": "en",
        "active": True,
        "verified": True,
    }
    assert client.post("/api/v1/resort-registry", json=registry).status_code == 201

    preferences = client.put(
        f"/api/v1/journeys/{journey_id}/communication-preferences",
        json={"email_allowed": True, "sms_allowed": False, "preferred_channel": "email"},
    )
    assert preferences.status_code == 200
    draft = client.post(
        f"/api/v1/journeys/{journey_id}/outreach/drafts",
        json={"channel": "email", "message_type": "initial"},
    )
    assert draft.status_code == 201
    message_id = draft.json()["id"]
    assert client.post(
        f"/api/v1/outreach/{message_id}/approve", json={"approved_by": "e2e.operator"}
    ).status_code == 200
    sent = client.post(f"/api/v1/outreach/{message_id}/simulate-send")
    assert sent.status_code == 200
    assert sent.json()["status"] == "simulated_sent"

    reply = client.post(
        f"/api/v1/journeys/{journey_id}/responses",
        json={
            "external_response_id": "e2e-reply-001",
            "channel": "email",
            "message_id": message_id,
            "text": "Yes, Monday at 10 AM for 2 players, please.",
        },
    )
    assert reply.status_code == 201
    assert reply.json()["intent"] == "interested"
    assert reply.json()["missing_fields"] == []

    resolved = client.post(
        f"/api/v1/journeys/{journey_id}/resolve-route",
        json={"requested_at": "2026-12-21T10:00:00-05:00", "guest_is_member": False},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "ready_for_routing"
    assert resolved.json()["route_decision"]["checks"]["operating_hours"] == "passed"
    assert resolved.json()["route_decision"]["checks"]["eligibility"] == "passed"

    request = client.post(
        f"/api/v1/journeys/{journey_id}/partner-requests",
        json={"requested_at": "2026-12-21T10:00:00-05:00"},
    )
    assert request.status_code == 201
    request_id = request.json()["id"]
    assert request.json()["status"] == "draft"
    assert client.post(f"/api/v1/partner-requests/{request_id}/simulate-submit").status_code == 409
    assert client.post(
        f"/api/v1/partner-requests/{request_id}/approve",
        json={"approved_by": "e2e.operator"},
    ).status_code == 200
    submitted = client.post(f"/api/v1/partner-requests/{request_id}/simulate-submit")
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "simulated_submitted"
    assert client.get(f"/api/v1/journeys/{journey_id}").json()["status"] == "awaiting_partner"

    decision = client.post(
        f"/api/v1/partner-requests/{request_id}/desk-decision",
        json={
            "decision": "confirm",
            "decided_by": "e2e.partner",
            "reference": "DEMO-E2E-001",
            "details": {"date": "2026-12-21", "tee_time": "10:00 AM"},
        },
    )
    assert decision.status_code == 200
    assert decision.json()["status"] == "confirmed"
    assert client.get(f"/api/v1/journeys/{journey_id}").json()["status"] == "experience_confirmed"

    outcome = client.post(
        f"/api/v1/journeys/{journey_id}/outcome/draft",
        json={"channel": "email"},
    )
    assert outcome.status_code == 201
    assert "confirmed" in outcome.json()["body"].lower()
    outcome_id = outcome.json()["id"]
    assert client.post(
        f"/api/v1/outreach/{outcome_id}/approve",
        json={"approved_by": "e2e.operator"},
    ).status_code == 200
    final_send = client.post(f"/api/v1/outreach/{outcome_id}/simulate-send")
    assert final_send.status_code == 200
    assert final_send.json()["status"] == "simulated_sent"

    final_journey = client.get(f"/api/v1/journeys/{journey_id}").json()
    assert final_journey["status"] == "experience_confirmed"
    assert final_journey["next_action"] == "outcome_communicated"
    audit = client.get(f"/api/v1/journeys/{journey_id}/communication-audit")
    assert audit.status_code == 200
    actions = [row["action"] for row in audit.json()]
    assert "message_approved" in actions
    assert "partner_request_simulated_submitted" in actions
    assert "partner_desk_decision" in actions
    assert "final_outcome_draft_created" in actions
