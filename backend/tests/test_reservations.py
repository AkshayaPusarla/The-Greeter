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


app.dependency_overrides[get_db] = override_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def sample_event(**overrides):
    event = {
        "event_id": "evt-1001",
        "event_type": "reservation.created",
        "reservation_id": "stay-5001",
        "guest_name": "Olivia Bennett",
        "guest_email": "olivia@example.com",
        "guest_phone": "+1-555-0100",
        "resort_id": "willow-cove",
        "resort_name": "The Willow Cove Resort",
        "resort_timezone": "America/New_York",
        "check_in": "2026-12-20",
        "check_out": "2026-12-24",
        "source": "simulator"
    }
    event.update(overrides)
    return event


def test_health_endpoint():
    assert client.get("/api/health").json()["status"] == "ok"


def test_create_reservation_creates_journey():
    response = client.post("/api/v1/reservations/events", json=sample_event())
    assert response.status_code == 202
    rows = client.get("/api/v1/reservations").json()
    assert len(rows) == 1
    assert rows[0]["journey_status"] == "reservation_received"
    assert rows[0]["guest_name"] == "Olivia Bennett"


def test_duplicate_event_is_rejected():
    event = sample_event()
    assert client.post("/api/v1/reservations/events", json=event).status_code == 202
    duplicate = client.post("/api/v1/reservations/events", json=event)
    assert duplicate.status_code == 409


def test_reservation_update_changes_stay_dates():
    client.post("/api/v1/reservations/events", json=sample_event())
    update = sample_event(event_id="evt-1002", event_type="reservation.updated", check_in="2026-12-21", check_out="2026-12-25")
    assert client.post("/api/v1/reservations/events", json=update).status_code == 202
    assert client.get("/api/v1/reservations").json()[0]["check_in"] == "2026-12-21"


def test_cancellation_updates_reservation_and_journey():
    client.post("/api/v1/reservations/events", json=sample_event())
    cancel = sample_event(event_id="evt-1003", event_type="reservation.cancelled")
    assert client.post("/api/v1/reservations/events", json=cancel).status_code == 202
    row = client.get("/api/v1/reservations").json()[0]
    assert row["status"] == "cancelled"
    assert row["journey_status"] == "reservation_cancelled"


def test_invalid_date_range_is_rejected():
    event = sample_event(check_in="2026-12-25", check_out="2026-12-20")
    assert client.post("/api/v1/reservations/events", json=event).status_code == 409
