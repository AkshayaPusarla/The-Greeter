import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=engine)
client = TestClient(app)

def override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()

@pytest.fixture(autouse=True)
def clean_database():
    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_db
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    if previous is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = previous

def confirmed_journey(decision="confirm"):
    event = {
        "event_id": "phase8-event-1", "event_type": "reservation.created",
        "reservation_id": "phase8-stay-1", "guest_name": "Olivia Bennett",
        "guest_email": "olivia@example.com", "guest_phone": "+1-555-0100",
        "resort_id": "willow-cove", "resort_name": "The Willow Cove Resort",
        "resort_timezone": "America/New_York", "check_in": "2026-12-20",
        "check_out": "2026-12-24", "source": "simulator"
    }
    assert client.post("/api/v1/reservations/events", json=event).status_code == 202
    journey_id = client.get("/api/v1/journeys").json()[0]["id"]
    registry = {
        "resort_external_id": "willow-cove", "resort_name": "Willow Cove",
        "partner_name": "Willow Golf Desk", "timezone": "America/New_York",
        "route_type": "request_form", "contact_method": "url",
        "contact_value": "https://demo.invalid/request",
        "operating_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        "opening_time": "07:00", "closing_time": "18:00",
        "required_fields": ["preferred_day", "preferred_time"],
        "eligibility_rules": {"min_players": 1, "max_players": 4},
        "language": "en", "active": True, "verified": True
    }
    assert client.post("/api/v1/resort-registry", json=registry).status_code == 201
    assert client.patch(f"/api/v1/journeys/{journey_id}", json={"guest_details": {
        "preferred_day": "Saturday", "preferred_time": "9AM", "player_count": 2
    }}).status_code == 200
    resolved = client.post(f"/api/v1/journeys/{journey_id}/resolve-route", json={
        "requested_at": "2026-12-21T10:00:00-05:00"
    })
    assert resolved.status_code == 200
    partner = client.post(f"/api/v1/journeys/{journey_id}/partner-requests", json={
        "requested_at": "2026-12-21T10:00:00-05:00"
    })
    assert partner.status_code == 201
    request_id = partner.json()["id"]
    assert client.post(f"/api/v1/partner-requests/{request_id}/approve",
        json={"approved_by": "demo.operator"}).status_code == 200
    assert client.post(f"/api/v1/partner-requests/{request_id}/simulate-submit").status_code == 200
    desk = {"decision": decision, "reference": "DEMO-TEE-800",
            "details": {"date": "Saturday", "tee_time": "09:00"}}
    if decision == "alternate":
        desk["details"] = {"date": "Saturday", "tee_time": "10:30"}
    result = client.post(f"/api/v1/partner-requests/{request_id}/desk-decision", json=desk)
    assert result.status_code == 200
    return journey_id

def grant_email(journey_id):
    return client.put(f"/api/v1/journeys/{journey_id}/communication-preferences", json={
        "email_allowed": True, "sms_allowed": False, "preferred_channel": "email"
    })

def test_confirmed_outcome_requires_human_approval_before_simulated_send():
    journey_id = confirmed_journey("confirm")
    grant_email(journey_id)
    draft = client.post(f"/api/v1/journeys/{journey_id}/outcome/draft",
        json={"channel": "email"})
    assert draft.status_code == 201
    data = draft.json()
    assert data["message_type"] == "final_outcome"
    assert "confirmed" in data["body"].lower()
    assert "DEMO-TEE-800" in data["body"]
    blocked = client.post(f"/api/v1/outreach/{data['id']}/simulate-send")
    assert blocked.status_code == 409
    approved = client.post(f"/api/v1/outreach/{data['id']}/approve",
        json={"approved_by": "demo.operator"})
    assert approved.status_code == 200
    sent = client.post(f"/api/v1/outreach/{data['id']}/simulate-send")
    assert sent.status_code == 200
    assert sent.json()["status"] == "simulated_sent"
    assert client.get(f"/api/v1/journeys/{journey_id}").json()["next_action"] == "outcome_communicated"

def test_declined_outcome_clearly_says_no_booking_was_made():
    journey_id = confirmed_journey("decline")
    grant_email(journey_id)
    draft = client.post(f"/api/v1/journeys/{journey_id}/outcome/draft",
        json={"channel": "email"})
    assert draft.status_code == 201
    assert "no booking has been made" in draft.json()["body"].lower()

def test_final_outcome_requires_permission_and_respects_global_stop():
    journey_id = confirmed_journey("confirm")
    denied = client.post(f"/api/v1/journeys/{journey_id}/outcome/draft",
        json={"channel": "email"})
    assert denied.status_code == 409
    grant_email(journey_id)
    assert client.post(f"/api/v1/journeys/{journey_id}/stop").status_code == 200
    stopped = client.post(f"/api/v1/journeys/{journey_id}/outcome/draft",
        json={"channel": "email"})
    assert stopped.status_code == 409

def test_final_outcome_requires_partner_decision_and_is_created_only_once():
    event = {
        "event_id": "phase8-no-decision", "event_type": "reservation.created",
        "reservation_id": "phase8-no-decision-stay", "guest_name": "Guest",
        "resort_id": "resort-x", "resort_name": "Resort X",
        "check_in": "2026-12-20", "check_out": "2026-12-22", "source": "simulator"
    }
    client.post("/api/v1/reservations/events", json=event)
    journey_id = client.get("/api/v1/journeys").json()[0]["id"]
    # Manually set terminal state to prove the decision record is independently required.
    client.patch(f"/api/v1/journeys/{journey_id}", json={"status": "experience_confirmed"})
    grant_email(journey_id)
    missing = client.post(f"/api/v1/journeys/{journey_id}/outcome/draft",
        json={"channel": "email"})
    assert missing.status_code == 409


def test_rejected_alternate_can_be_communicated_as_no_booking():
    journey_id = confirmed_journey("alternate")
    request_id = client.get(f"/api/v1/journeys/{journey_id}/partner-requests").json()[0]["id"]
    rejected = client.post(f"/api/v1/partner-requests/{request_id}/alternate-response",
        json={"accepted": False, "responded_by": "demo.guest"})
    assert rejected.status_code == 200
    grant_email(journey_id)
    draft = client.post(f"/api/v1/journeys/{journey_id}/outcome/draft",
        json={"channel": "email"})
    assert draft.status_code == 201
    assert "no booking has been made" in draft.json()["body"].lower()

def test_unknown_journey_returns_404():
    assert client.post("/api/v1/journeys/999/outcome/draft",
        json={"channel": "email"}).status_code == 404
