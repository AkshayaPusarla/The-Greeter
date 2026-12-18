from datetime import date, datetime, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app
from app.models import Guest, Resort, Reservation, GuestJourney
from app.partner_models import PartnerRequest, PartnerDeskDecision
from app.response_models import GuestResponse
from app.outreach_models import OutreachMessage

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

def seed_reporting_data():
    db = TestingSession()
    guest = Guest(full_name="Olivia Bennett", email="olivia@example.com")
    resort = Resort(external_id="willow", name="Willow Cove", timezone="America/New_York")
    db.add_all([guest, resort])
    db.flush()
    reservation = Reservation(external_id="stay-1", guest=guest, resort=resort,
        check_in="2026-12-20", check_out="2026-12-24", status="confirmed", source="demo")
    db.add(reservation)
    db.flush()
    journey = GuestJourney(reservation=reservation, status="experience_confirmed",
        experience_type="golf", next_action="outcome_communicated",
        guest_details="{}", missing_fields="[]", reservation_evidence="{}")
    db.add(journey)
    db.flush()
    request = PartnerRequest(journey_id=journey.id, route_type="request_form",
        partner_name="Willow Desk", contact_method="url", contact_value="https://demo.invalid",
        request_payload="{}", status="confirmed", submission_count=1)
    db.add(request)
    db.flush()
    db.add(PartnerDeskDecision(partner_request_id=request.id, decision="confirm",
        reference="DEMO-1", details='{"tee_time":"09:00","confirmed_amount":125.50,"currency":"USD"}'))
    db.add(GuestResponse(external_response_id="response-1", journey_id=journey.id,
        channel="email", raw_text="Saturday at 9, two players", intent="providing_details",
        extracted_details="{}", missing_fields="[]", requires_operator_review=False))
    db.add(OutreachMessage(journey_id=journey.id, channel="email", touch_number=1,
        message_type="final_outcome", body="Confirmed", status="simulated_sent"))
    db.commit()
    journey_id = journey.id
    db.close()
    return journey_id

def test_reporting_summary_aggregates_real_workflow_records():
    seed_reporting_data()
    response = client.get("/api/v1/reports/summary")
    assert response.status_code == 200
    data = response.json()
    assert data["kpis"]["total_journeys"] == 1
    assert data["kpis"]["confirmed_experiences"] == 1
    assert data["kpis"]["guest_responded_journeys"] == 1
    assert data["kpis"]["guest_responses"] == 1
    assert data["kpis"]["response_rate_percent"] == 100.0
    assert data["kpis"]["attach_rate_percent"] == 100.0
    assert data["performance_by_resort"][0]["resort"] == "Willow Cove"
    assert data["performance_by_route"][0]["route_type"] == "request_form"
    assert data["performance_by_route"][0]["confirmed"] == 1
    assert data["performance_by_channel"][0]["simulated_sent"] == 1
    assert data["revenue"]["available"] is True
    assert data["revenue"]["amount"] == 125.5
    assert data["revenue"]["currency"] == "USD"
    assert data["revenue"]["missing_amounts"] == 0

def test_reporting_summary_supports_date_filters():
    seed_reporting_data()
    included = client.get("/api/v1/reports/summary?from_date=2020-01-01&to_date=2030-01-01")
    excluded = client.get("/api/v1/reports/summary?from_date=2030-01-01")
    assert included.status_code == 200
    assert included.json()["kpis"]["total_journeys"] == 1
    assert excluded.status_code == 200
    assert excluded.json()["kpis"]["total_journeys"] == 0

def test_reporting_summary_rejects_inverted_date_range():
    response = client.get("/api/v1/reports/summary?from_date=2026-12-31&to_date=2026-12-01")
    assert response.status_code == 422

def test_empty_reporting_summary_returns_zero_counts():
    response = client.get("/api/v1/reports/summary")
    assert response.status_code == 200
    assert response.json()["kpis"]["total_journeys"] == 0
    assert response.json()["priority_queue"] == []
    assert response.json()["revenue"]["available"] is False
