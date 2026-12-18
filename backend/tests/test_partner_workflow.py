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

def ready_journey():
    event = {"event_id":"p7-event","event_type":"reservation.created","reservation_id":"p7-stay",
        "guest_name":"Olivia Bennett","guest_email":"olivia@example.com","guest_phone":"+1-555-0100",
        "resort_id":"willow-cove","resort_name":"Willow Cove","resort_timezone":"America/New_York",
        "check_in":"2026-12-20","check_out":"2026-12-24","source":"simulator"}
    assert client.post("/api/v1/reservations/events", json=event).status_code == 202
    journey_id = client.get("/api/v1/journeys").json()[0]["id"]
    registry = {"resort_external_id":"willow-cove","resort_name":"Willow Cove",
        "partner_name":"Willow Golf Desk","timezone":"America/New_York","route_type":"request_form",
        "contact_method":"url","contact_value":"https://demo.invalid/request",
        "operating_days":["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"],
        "opening_time":"07:00","closing_time":"18:00",
        "required_fields":["preferred_day","preferred_time"],"eligibility_rules":{"min_players":1,"max_players":4},
        "language":"en","active":True,"verified":True,"relationship_status":"active","relationship_evidence":"Signed agreement recorded in test fixture."}
    assert client.post("/api/v1/resort-registry", json=registry).status_code == 201
    assert client.patch(f"/api/v1/journeys/{journey_id}", json={"guest_details":{
        "preferred_day":"Saturday","preferred_time":"9AM","player_count":2}}).status_code == 200
    resolved = client.post(f"/api/v1/journeys/{journey_id}/resolve-route", json={
        "requested_at":"2026-12-21T10:00:00-05:00"})
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "ready_for_routing"
    return journey_id

def create_request(journey_id):
    return client.post(f"/api/v1/journeys/{journey_id}/partner-requests", json={
        "requested_at":"2026-12-21T10:00:00-05:00","operator_notes":"Guest prefers morning tee time."})

def approve_and_submit(request_id):
    assert client.post(f"/api/v1/partner-requests/{request_id}/approve",
        json={"approved_by":"demo.operator"}).status_code == 200
    return client.post(f"/api/v1/partner-requests/{request_id}/simulate-submit")

def test_link_route_does_not_create_a_partner_desk_request():
    journey = ready_journey()
    registry = client.get("/api/v1/resort-registry").json()[0]
    registry["route_type"] = "partner_online"
    registry["contact_method"] = "url"
    registry["contact_value"] = "https://demo.invalid/partner"
    assert client.post("/api/v1/resort-registry", json=registry).status_code == 201
    resolved = client.post(f"/api/v1/journeys/{journey}/resolve-route", json={"requested_at":"2026-12-21T10:00:00-05:00"})
    assert resolved.status_code == 200
    response = create_request(journey)
    assert response.status_code == 400
    assert "does not create a partner desk request" in response.json()["detail"]


def test_partner_request_is_prepared_from_verified_route_and_guest_data():
    journey = ready_journey()
    response = create_request(journey)
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "draft"
    assert data["route_type"] == "request_form"
    assert data["partner_name"] == "Willow Golf Desk"
    assert data["request_payload"]["guest_name"] == "Olivia Bennett"
    assert data["request_payload"]["player_count"] == 2
    assert client.get(f"/api/v1/journeys/{journey}").json()["next_action"] == "operator_review_partner_request"

def test_partner_request_blocked_until_journey_route_is_ready():
    event = {"event_id":"p7-not-ready","event_type":"reservation.created","reservation_id":"p7-not-ready-stay",
        "guest_name":"Guest","resort_id":"no-registry","resort_name":"No Registry",
        "check_in":"2026-12-20","check_out":"2026-12-22","source":"simulator"}
    client.post("/api/v1/reservations/events", json=event)
    journey = client.get("/api/v1/journeys").json()[0]["id"]
    response = create_request(journey)
    assert response.status_code == 409

def test_human_approval_required_before_simulated_submission():
    journey = ready_journey()
    request = create_request(journey).json()
    blocked = client.post(f"/api/v1/partner-requests/{request['id']}/simulate-submit")
    assert blocked.status_code == 409
    submitted = approve_and_submit(request["id"])
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "simulated_submitted"
    assert submitted.json()["submission_count"] == 1
    assert client.get(f"/api/v1/journeys/{journey}").json()["status"] == "awaiting_partner"

def test_partner_confirmation_is_the_only_booking_confirmation():
    journey = ready_journey()
    request = create_request(journey).json()
    assert approve_and_submit(request["id"]).status_code == 200
    decision = client.post(f"/api/v1/partner-requests/{request['id']}/desk-decision",
        json={"decision":"confirm","reference":"DEMO-TEE-100","details":{"tee_time":"09:00"}})
    assert decision.status_code == 200
    assert decision.json()["status"] == "confirmed"
    assert client.get(f"/api/v1/journeys/{journey}").json()["status"] == "experience_confirmed"
    history = client.get(f"/api/v1/partner-requests/{request['id']}/decisions").json()
    assert len(history) == 1 and history[0]["decision"] == "confirm"

def test_alternate_requires_guest_acceptance_then_operator_resubmission():
    journey = ready_journey()
    request = create_request(journey).json()
    approve_and_submit(request["id"])
    alternate = client.post(f"/api/v1/partner-requests/{request['id']}/desk-decision",
        json={"decision":"alternate","details":{"preferred_time":"10:30AM","date":"Saturday"}})
    assert alternate.status_code == 200
    assert client.get(f"/api/v1/journeys/{journey}").json()["status"] == "partner_alternate_offered"
    accepted = client.post(f"/api/v1/partner-requests/{request['id']}/alternate-response",
        json={"accepted":True})
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "alternate_accepted"
    assert client.get(f"/api/v1/journeys/{journey}").json()["next_action"] == "operator_review_alternate_and_resubmit"
    resubmitted = client.post(f"/api/v1/partner-requests/{request['id']}/simulate-submit")
    assert resubmitted.status_code == 200
    assert resubmitted.json()["submission_count"] == 2
    assert client.post(f"/api/v1/partner-requests/{request['id']}/desk-decision",
        json={"decision":"confirm","reference":"DEMO-TEE-101"}).json()["status"] == "confirmed"

def test_declined_alternate_closes_experience_without_booking():
    journey = ready_journey()
    request = create_request(journey).json()
    approve_and_submit(request["id"])
    client.post(f"/api/v1/partner-requests/{request['id']}/desk-decision",
        json={"decision":"alternate","details":{"preferred_time":"10:30AM"}})
    rejected = client.post(f"/api/v1/partner-requests/{request['id']}/alternate-response",
        json={"accepted":False})
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "alternate_rejected"
    assert client.get(f"/api/v1/journeys/{journey}").json()["status"] == "experience_declined"

def test_alternate_decision_must_include_offer_details_and_decision_requires_submission():
    journey = ready_journey()
    request = create_request(journey).json()
    blocked = client.post(f"/api/v1/partner-requests/{request['id']}/desk-decision",
        json={"decision":"confirm"})
    assert blocked.status_code == 409
    approve_and_submit(request["id"])
    blocked_alt = client.post(f"/api/v1/partner-requests/{request['id']}/desk-decision",
        json={"decision":"alternate","details":{}})
    assert blocked_alt.status_code == 409

def test_partner_request_lists_decisions_and_unknown_resources():
    journey = ready_journey()
    assert client.get("/api/v1/partner-requests/999").status_code == 404
    assert client.get("/api/v1/journeys/999/partner-requests").status_code == 404
    request = create_request(journey).json()
    assert len(client.get(f"/api/v1/journeys/{journey}/partner-requests").json()) == 1
    assert client.get(f"/api/v1/partner-requests/{request['id']}/decisions").json() == []

def test_partner_request_rejects_naive_timestamp():
    journey = ready_journey()
    response = client.post(f"/api/v1/journeys/{journey}/partner-requests", json={
        "requested_at":"2026-12-21T10:00:00"})
    assert response.status_code == 422
