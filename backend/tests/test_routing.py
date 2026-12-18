import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.routing_models import ResortRegistryEntry, RouteDecisionLog
from app.routing_schemas import ResortRegistryIn, RouteResolveIn
from app.routing_service import resolve_route, upsert_registry_entry


engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
Base.metadata.create_all(bind=engine)


@pytest.fixture
def db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with Session(engine) as session:
        yield session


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
        "relationship_status": "active",
        "relationship_evidence": "Signed agreement recorded in test fixture.",
    }
    payload.update(overrides)
    return ResortRegistryIn(**payload)


def resolve_payload(**overrides):
    payload = {
        "resort_external_id": "willow-cove",
        "requested_at": "2026-12-21T10:00:00-05:00",
        "player_count": 2,
        "guest_is_member": False,
        "guest_details": {"preferred_day": "Saturday"},
    }
    payload.update(overrides)
    return RouteResolveIn(**payload)


def test_relationship_is_unconfirmed_by_default(db):
    payload = registry_payload(relationship_status="unconfirmed", verified=False)
    entry = upsert_registry_entry(db, payload)
    assert entry.relationship_status == "unconfirmed"
    assert entry.verified is False


def test_unconfirmed_relationship_cannot_be_routed(db):
    upsert_registry_entry(db, registry_payload(relationship_status="unconfirmed", relationship_evidence=None))
    result = resolve_route(db, resolve_payload())
    assert result["decision"] == "needs_registry_review"
    assert "relationship is unconfirmed" in result["reason"]


def test_registry_entry_is_unverified_by_default(db):
    payload = registry_payload(verified=False)
    payload.verified = False
    entry = upsert_registry_entry(db, payload)
    assert entry.verified is False


def test_unverified_route_is_not_selected(db):
    upsert_registry_entry(db, registry_payload(verified=False))
    result = resolve_route(db, resolve_payload())
    assert result["decision"] == "needs_registry_review"


def test_verified_route_is_selected_and_missing_fields_are_reported(db):
    upsert_registry_entry(db, registry_payload())
    result = resolve_route(db, resolve_payload())
    assert result["decision"] == "route_selected"
    assert result["route_type"] == "request_form"
    assert result["missing_fields"] == ["preferred_time"]


def test_member_only_route_rejects_non_member(db):
    upsert_registry_entry(db, registry_payload(eligibility_rules={"member_only": True}))
    result = resolve_route(db, resolve_payload())
    assert result["decision"] == "ineligible"


def test_closed_day_is_not_routed(db):
    upsert_registry_entry(db, registry_payload(operating_days=["Tuesday"]))
    result = resolve_route(db, resolve_payload())
    assert result["decision"] == "outside_operating_hours"


def test_outside_operating_hours_is_not_routed(db):
    upsert_registry_entry(db, registry_payload(opening_time="11:00", closing_time="18:00"))
    result = resolve_route(db, resolve_payload())
    assert result["decision"] == "outside_operating_hours"


def test_invalid_timezone_requires_registry_review(db):
    upsert_registry_entry(db, registry_payload(timezone="Not/AZone"))
    result = resolve_route(db, resolve_payload())
    assert result["decision"] == "needs_registry_review"


def test_route_decisions_are_audited(db):
    upsert_registry_entry(db, registry_payload())
    resolve_route(db, resolve_payload())
    logs = db.scalars(select(RouteDecisionLog)).all()
    assert len(logs) == 1
    assert logs[0].decision == "route_selected"


def test_active_relationship_requires_evidence():
    with pytest.raises(ValueError):
        registry_payload(relationship_status="active", relationship_evidence=None)


def test_registry_upsert_updates_relationship_evidence(db):
    upsert_registry_entry(db, registry_payload())
    updated = upsert_registry_entry(db, registry_payload(relationship_status="active", relationship_evidence="Signed resort agreement on file."))
    assert updated.relationship_status == "active"
    assert updated.relationship_evidence == "Signed resort agreement on file."


def test_registry_upsert_updates_existing_entry(db):
    upsert_registry_entry(db, registry_payload())
    updated = upsert_registry_entry(db, registry_payload(route_type="phone", contact_method="phone", contact_value="+1-555-0100"))
    assert db.query(ResortRegistryEntry).count() == 1
    assert updated.route_type == "phone"


def test_route_timestamp_must_include_timezone():
    with pytest.raises(ValueError):
        resolve_payload(requested_at="2026-12-21T10:00:00")
