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

def create_journey():
    event = {
        "event_id": "outreach-event-1", "event_type": "reservation.created",
        "reservation_id": "outreach-stay-1", "guest_name": "Olivia Bennett",
        "guest_email": "olivia@example.com", "guest_phone": "+1-555-0100",
        "resort_id": "willow-cove", "resort_name": "The Willow Cove Resort",
        "resort_timezone": "America/New_York", "check_in": "2026-12-20",
        "check_out": "2026-12-24", "source": "simulator"
    }
    response = client.post("/api/v1/reservations/events", json=event)
    assert response.status_code == 202
    return client.get("/api/v1/journeys").json()[0]["id"]

def grant_email(journey_id):
    return client.put(f"/api/v1/journeys/{journey_id}/communication-preferences", json={
        "email_allowed": True, "sms_allowed": False, "preferred_channel": "email"
    })

def create_email_draft(journey_id):
    return client.post(f"/api/v1/journeys/{journey_id}/outreach/drafts", json={"channel": "email"})

def test_preferences_default_to_no_permission():
    journey_id = create_journey()
    response = client.get(f"/api/v1/journeys/{journey_id}/communication-preferences")
    assert response.status_code == 200
    assert response.json()["email_allowed"] is False
    assert response.json()["sms_allowed"] is False
    assert response.json()["stopped"] is False

def test_draft_is_blocked_without_explicit_channel_permission():
    journey_id = create_journey()
    response = create_email_draft(journey_id)
    assert response.status_code == 409
    assert "permission" in response.json()["detail"].lower()

def test_draft_requires_permission_and_starts_in_draft_state():
    journey_id = create_journey()
    assert grant_email(journey_id).status_code == 200
    response = create_email_draft(journey_id)
    assert response.status_code == 201
    assert response.json()["status"] == "draft"
    assert response.json()["channel"] == "email"
    assert "Olivia Bennett" in response.json()["body"]
    assert "The Willow Cove Resort" in response.json()["body"]

def test_only_draft_can_be_edited_and_human_approval_required_before_send():
    journey_id = create_journey()
    grant_email(journey_id)
    draft = create_email_draft(journey_id).json()
    blocked_send = client.post(f"/api/v1/outreach/{draft['id']}/simulate-send")
    assert blocked_send.status_code == 409

    edited = client.patch(f"/api/v1/outreach/{draft['id']}", json={
        "subject": "A golf experience during your stay",
        "body": "Hello Olivia, may we help arrange a golf experience?"
    })
    assert edited.status_code == 200
    assert edited.json()["body"].startswith("Hello Olivia")

    approved = client.post(f"/api/v1/outreach/{draft['id']}/approve", json={"approved_by": "demo.operator"})
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["approved_by"] == "demo.operator"

    sent = client.post(f"/api/v1/outreach/{draft['id']}/simulate-send")
    assert sent.status_code == 200
    assert sent.json()["status"] == "simulated_sent"
    assert sent.json()["simulated_sent_at"] is not None

def test_stop_is_global_and_blocks_approval_and_simulated_send():
    journey_id = create_journey()
    grant_email(journey_id)
    draft = create_email_draft(journey_id).json()
    stopped = client.post(f"/api/v1/journeys/{journey_id}/stop")
    assert stopped.status_code == 200
    assert stopped.json()["stopped"] is True
    assert stopped.json()["email_allowed"] is False
    assert stopped.json()["sms_allowed"] is False
    approval = client.post(f"/api/v1/outreach/{draft['id']}/approve", json={"approved_by": "operator"})
    assert approval.status_code == 409
    new_draft = create_email_draft(journey_id)
    assert new_draft.status_code == 409

def test_preferred_channel_is_enforced():
    journey_id = create_journey()
    grant_email(journey_id)
    response = client.post(f"/api/v1/journeys/{journey_id}/outreach/drafts", json={"channel": "sms"})
    assert response.status_code == 409
    assert "preferred channel" in response.json()["detail"].lower()

def test_one_channel_only_and_one_follow_up_limit():
    journey_id = create_journey()
    grant_email(journey_id)
    first = create_email_draft(journey_id)
    assert first.status_code == 201
    assert client.post(f"/api/v1/outreach/{first.json()['id']}/approve", json={"approved_by": "operator"}).status_code == 200
    assert client.post(f"/api/v1/outreach/{first.json()['id']}/simulate-send").status_code == 200

    mixed = client.post(f"/api/v1/journeys/{journey_id}/outreach/drafts", json={"channel": "sms", "message_type": "follow_up"})
    assert mixed.status_code == 409
    follow_up = client.post(f"/api/v1/journeys/{journey_id}/outreach/drafts", json={"channel": "email", "message_type": "follow_up"})
    assert follow_up.status_code == 201
    assert follow_up.json()["touch_number"] == 2
    assert client.post(f"/api/v1/outreach/{follow_up.json()['id']}/approve", json={"approved_by": "operator"}).status_code == 200
    assert client.post(f"/api/v1/outreach/{follow_up.json()['id']}/simulate-send").status_code == 200

    second_follow_up = client.post(f"/api/v1/journeys/{journey_id}/outreach/drafts", json={"channel": "email", "message_type": "follow_up"})
    assert second_follow_up.status_code == 409

def test_outreach_list_and_unknown_journey():
    journey_id = create_journey()
    assert client.get("/api/v1/journeys/999/outreach").status_code == 404
    grant_email(journey_id)
    draft = create_email_draft(journey_id)
    assert draft.status_code == 201
    response = client.get(f"/api/v1/journeys/{journey_id}/outreach")
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_communication_audit_records_outreach_lifecycle():
    journey_id = create_journey()
    grant_email(journey_id)
    draft = create_email_draft(journey_id).json()
    client.patch(f"/api/v1/outreach/{draft['id']}", json={"body": "Edited demo message"})
    client.post(f"/api/v1/outreach/{draft['id']}/approve", json={"approved_by": "audit.operator"})
    client.post(f"/api/v1/outreach/{draft['id']}/simulate-send")
    actions = [item["action"] for item in client.get(
        f"/api/v1/journeys/{journey_id}/communication-audit"
    ).json()]
    assert actions == ["preferences_updated", "draft_created", "draft_edited", "message_approved", "simulated_send"]
