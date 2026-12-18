from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import pytest
from app.database import Base, get_db
from app.main import app

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
client = TestClient(app)

def override_db():
    db = TestingSession()
    try: yield db
    finally: db.close()

@pytest.fixture(autouse=True)
def clean_database():
    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_db
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    if previous is None: app.dependency_overrides.pop(get_db, None)
    else: app.dependency_overrides[get_db] = previous

def create_journey():
    event = {"event_id":"phase6-event","event_type":"reservation.created","reservation_id":"phase6-stay",
        "guest_name":"Olivia Bennett","guest_email":"olivia@example.com","guest_phone":"+1-555-0100",
        "resort_id":"willow-cove","resort_name":"Willow Cove","resort_timezone":"America/New_York",
        "check_in":"2026-12-20","check_out":"2026-12-24","source":"simulator"}
    assert client.post("/api/v1/reservations/events", json=event).status_code == 202
    return client.get("/api/v1/journeys").json()[0]["id"]

def test_interested_response_extracts_day_time_and_players():
    journey = create_journey()
    result = client.post(f"/api/v1/journeys/{journey}/responses", json={
        "external_response_id":"reply-1","channel":"email","text":"Yes! Saturday around 9 AM for 2 players."
    })
    assert result.status_code == 201
    assert result.json()["intent"] == "interested"
    assert result.json()["extracted_details"] == {"preferred_day":"Saturday","preferred_time":"9AM","player_count":2}
    updated = client.get(f"/api/v1/journeys/{journey}").json()
    assert updated["status"] == "ready_for_routing"
    assert updated["next_action"] == "resolve_partner_route"

def test_missing_fields_are_recorded():
    journey = create_journey()
    result = client.post(f"/api/v1/journeys/{journey}/responses", json={
        "external_response_id":"reply-2","channel":"sms","text":"Yes, Saturday works."
    })
    assert result.status_code == 201
    assert result.json()["missing_fields"] == ["preferred_time", "player_count"]
    assert client.get(f"/api/v1/journeys/{journey}").json()["status"] == "needs_guest_details"

def test_ambiguous_response_requires_operator_review():
    journey = create_journey()
    result = client.post(f"/api/v1/journeys/{journey}/responses", json={
        "external_response_id":"reply-3","channel":"email","text":"Maybe, let me check."
    })
    assert result.status_code == 201
    assert result.json()["intent"] == "ambiguous"
    assert result.json()["requires_operator_review"] is True
    assert client.get(f"/api/v1/journeys/{journey}").json()["next_action"] == "operator_review_ambiguous_guest_response"

def test_decline_updates_journey():
    journey = create_journey()
    result = client.post(f"/api/v1/journeys/{journey}/responses", json={
        "external_response_id":"reply-4","channel":"email","text":"No thanks, not interested."
    })
    assert result.status_code == 201
    assert result.json()["intent"] == "declined"
    assert client.get(f"/api/v1/journeys/{journey}").json()["status"] == "experience_declined"

def test_stop_reply_suppresses_all_channels():
    journey = create_journey()
    result = client.post(f"/api/v1/journeys/{journey}/responses", json={
        "external_response_id":"reply-5","channel":"sms","text":"STOP"
    })
    assert result.status_code == 201
    assert result.json()["intent"] == "stop"
    pref = client.get(f"/api/v1/journeys/{journey}/communication-preferences").json()
    assert pref["stopped"] is True and pref["email_allowed"] is False and pref["sms_allowed"] is False

def test_duplicate_response_is_rejected():
    journey = create_journey()
    payload = {"external_response_id":"reply-6","channel":"email","text":"Yes"}
    assert client.post(f"/api/v1/journeys/{journey}/responses", json=payload).status_code == 201
    assert client.post(f"/api/v1/journeys/{journey}/responses", json=payload).status_code == 409

def test_response_requires_matching_simulated_sent_message():
    journey = create_journey()
    result = client.post(f"/api/v1/journeys/{journey}/responses", json={
        "external_response_id":"reply-7","channel":"email","message_id":999,"text":"Yes"
    })
    assert result.status_code == 409

def test_response_list_and_unknown_journey():
    journey = create_journey()
    assert client.get("/api/v1/journeys/999/responses").status_code == 404
    assert client.post(f"/api/v1/journeys/{journey}/responses", json={
        "external_response_id":"reply-8","channel":"email","text":"Saturday 9 AM for 2 players"
    }).status_code == 201
    assert len(client.get(f"/api/v1/journeys/{journey}/responses").json()) == 1
