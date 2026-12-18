import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app import routing_models  # noqa: F401 - register routing tables


engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=engine)


def override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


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
        "verified": True,
    }
    payload.update(overrides)
    return payload


def resolve_payload(**overrides):
    payload = {
        "resort_external_id": "willow-cove",
        "requested_at": "2026-12-21T10:00:00-05:00",
        "player_count": 2,
        "guest_is_member": False,
        "guest_details": {"preferred_day": "Saturday"},
    }
    payload.update(overrides)
    return payload


def test_registry_entry_is_unverified_by_default():
    payload = registry_payload(verified=False)
    response = client.post("/api/v1/resort-registry", json=payload)
    assert response.status_code == 201
    assert response.json()["verified"] is False


def test_unverified_route_is_not_selected():
    client.post("/api/v1/resort-registry", json=registry_payload(verified=False))
    result = client.post("/api/v1/routes/resolve", json=resolve_payload()).json()
    assert result["decision"] == "needs_registry_review"


def test_verified_route_is_selected_and_missing_fields_are_reported():
    client.post("/api/v1/resort-registry", json=registry_payload())
    result = client.post("/api/v1/routes/resolve", json=resolve_payload()).json()
    assert result["decision"] == "route_selected"
    assert result["route_type"] == "request_form"
    assert result["missing_fields"] == ["preferred_time"]


def test_member_only_route_rejects_non_member():
    client.post("/api/v1/resort-registry", json=registry_payload(eligibility_rules={"member_only": True}))
    result = client.post("/api/v1/routes/resolve", json=resolve_payload()).json()
    assert result["decision"] == "ineligible"


def test_closed_day_is_not_routed():
    client.post("/api/v1/resort-registry", json=registry_payload(operating_days=["Tuesday"]))
    result = client.post("/api/v1/routes/resolve", json=resolve_payload()).json()
    assert result["decision"] == "outside_operating_hours"


def test_invalid_timezone_requires_registry_review():
    client.post("/api/v1/resort-registry", json=registry_payload(timezone="Not/AZone"))
    result = client.post("/api/v1/routes/resolve", json=resolve_payload()).json()
    assert result["decision"] == "needs_registry_review"
