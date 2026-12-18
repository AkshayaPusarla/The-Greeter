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

def override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()

client = TestClient(app)

@pytest.fixture(autouse=True)
def use_test_database():
    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_db
    yield
    if previous is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = previous

@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield

def event(**overrides):
    payload = {
        "event_id":"journey-evt-1","event_type":"reservation.created","reservation_id":"journey-stay-1",
        "guest_name":"Olivia Bennett","guest_email":"olivia@example.com","guest_phone":"+1-555-0100",
        "resort_id":"willow-cove","resort_name":"The Willow Cove Resort","resort_timezone":"America/New_York",
        "check_in":"2026-12-20","check_out":"2026-12-24","source":"simulator"
    }
    payload.update(overrides)
    return payload

def test_reservation_creates_prefilled_journey():
    assert client.post("/api/v1/reservations/events", json=event()).status_code == 202
    response = client.get("/api/v1/journeys")
    assert response.status_code == 200
    journey = response.json()[0]
    assert journey["status"] == "reservation_received"
    assert journey["experience_type"] == "golf"
    assert journey["next_action"] == "validate_reservation"
    assert journey["guest_details"]["guest_name"] == "Olivia Bennett"
    assert journey["reservation_evidence"]["event_id"] == "journey-evt-1"
    assert journey["last_event_id"] == "journey-evt-1"

def test_journey_detail_returns_404_for_unknown_id():
    assert client.get("/api/v1/journeys/999").status_code == 404

def test_journey_update_changes_status_and_details():
    client.post("/api/v1/reservations/events", json=event())
    response = client.patch("/api/v1/journeys/1", json={
        "status":"needs_guest_details","next_action":"request_missing_guest_details",
        "guest_details":{"preferred_day":"Saturday","player_count":2},"missing_fields":["preferred_time"]
    })
    assert response.status_code == 200
    assert response.json()["status"] == "needs_guest_details"
    assert response.json()["missing_fields"] == ["preferred_time"]
    assert response.json()["guest_details"]["player_count"] == 2

def test_reservation_update_refreshes_journey_evidence():
    client.post("/api/v1/reservations/events", json=event())
    updated = event(event_id="journey-evt-2",event_type="reservation.updated",check_in="2026-12-21",check_out="2026-12-25")
    assert client.post("/api/v1/reservations/events", json=updated).status_code == 202
    journey = client.get("/api/v1/journeys/1").json()
    assert journey["status"] == "reservation_updated"
    assert journey["reservation_evidence"]["event_id"] == "journey-evt-2"
    assert journey["next_action"] == "revalidate_reservation"

def test_cancellation_marks_journey_for_closure():
    client.post("/api/v1/reservations/events", json=event())
    cancelled = event(event_id="journey-evt-3",event_type="reservation.cancelled")
    assert client.post("/api/v1/reservations/events", json=cancelled).status_code == 202
    journey = client.get("/api/v1/journeys/1").json()
    assert journey["status"] == "reservation_cancelled"
    assert journey["next_action"] == "close_cancelled_journey"

 
def registry_payload(**overrides):
    payload = {
        "resort_external_id": "willow-cove",
        "resort_name": "The Willow Cove Resort",
        "partner_name": "Willow Golf Desk",
        "timezone": "America/New_York",
        "route_type": "request_form",
        "contact_method": "url",
        "contact_value": "https://demo.invalid/request",
        "operating_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        "opening_time": "07:00",
        "closing_time": "18:00",
        "required_fields": ["preferred_day", "preferred_time"],
        "eligibility_rules": {"min_players": 1, "max_players": 4},
        "language": "en",
        "active": True,
        "verified": True
    }
    payload.update(overrides)
    return payload


def create_journey():
    response = client.post("/api/v1/reservations/events", json=event())
    assert response.status_code == 202
    return client.get("/api/v1/journeys").json()[0]["id"]


def test_journey_route_resolution_persists_missing_fields_and_next_action():
    journey_id = create_journey()
    assert client.post("/api/v1/resort-registry", json=registry_payload()).status_code == 201
    client.patch(f"/api/v1/journeys/{journey_id}", json={
        "guest_details": {
            "guest_name": "Olivia Bennett", "guest_email": "olivia@example.com",
            "player_count": 2, "preferred_day": "Saturday"
        }
    })
    response = client.post(f"/api/v1/journeys/{journey_id}/resolve-route", json={
        "requested_at": "2026-12-21T10:00:00-05:00"
    })
    assert response.status_code == 200
    journey = response.json()
    assert journey["route_decision"]["decision"] == "route_selected"
    assert journey["route_decision"]["route_type"] == "request_form"
    assert journey["missing_fields"] == ["preferred_time"]
    assert journey["status"] == "needs_guest_details"
    assert journey["next_action"] == "request_missing_guest_details"


def test_journey_route_resolution_requires_verified_registry():
    journey_id = create_journey()
    assert client.post("/api/v1/resort-registry", json=registry_payload(verified=False)).status_code == 201
    response = client.post(f"/api/v1/journeys/{journey_id}/resolve-route", json={
        "requested_at": "2026-12-21T10:00:00-05:00"
    })
    assert response.status_code == 200
    journey = response.json()
    assert journey["route_decision"]["decision"] == "needs_registry_review"
    assert journey["status"] == "needs_registry_review"
    assert journey["next_action"] == "operator_verify_resort_registry"


def test_journey_route_resolution_sets_ready_for_human_review_when_complete():
    journey_id = create_journey()
    assert client.post("/api/v1/resort-registry", json=registry_payload(required_fields=[])).status_code == 201
    client.patch(f"/api/v1/journeys/{journey_id}", json={
        "guest_details": {"guest_name": "Olivia Bennett", "player_count": 2}
    })
    response = client.post(f"/api/v1/journeys/{journey_id}/resolve-route", json={
        "requested_at": "2026-12-21T10:00:00-05:00"
    })
    assert response.status_code == 200
    journey = response.json()
    assert journey["route_decision"]["decision"] == "route_selected"
    assert journey["missing_fields"] == []
    assert journey["status"] == "ready_for_routing"
    assert journey["next_action"] == "prepare_partner_request_for_human_review"


def test_journey_route_resolution_returns_404_for_unknown_journey():
    response = client.post("/api/v1/journeys/999/resolve-route", json={
        "requested_at": "2026-12-21T10:00:00-05:00"
    })
    assert response.status_code == 404


def test_journey_route_resolution_rejects_naive_requested_at():
    journey_id = create_journey()
    response = client.post(f"/api/v1/journeys/{journey_id}/resolve-route", json={
        "requested_at": "2026-12-21T10:00:00"
    })
    assert response.status_code == 422

 
def test_journey_route_resolution_requests_player_count_when_missing():
    journey_id = create_journey()
    assert client.post("/api/v1/resort-registry", json=registry_payload()).status_code == 201
    response = client.post(f"/api/v1/journeys/{journey_id}/resolve-route", json={
        "requested_at": "2026-12-21T10:00:00-05:00"
    })
    assert response.status_code == 200
    journey = response.json()
    assert journey["route_decision"]["decision"] == "needs_guest_details"
    assert journey["missing_fields"] == ["player_count", "preferred_day", "preferred_time"]
    assert journey["status"] == "needs_guest_details"
    assert journey["next_action"] == "request_missing_guest_details"
