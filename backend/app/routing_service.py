import json
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from sqlalchemy import select
from sqlalchemy.orm import Session
from .routing_models import ResortRegistryEntry, RouteDecisionLog
from .routing_schemas import ResortRegistryIn, RouteResolveIn

VALID_ROUTE_TYPES = {
    "honors_golf", "partner_online", "request_form", "phone", "email",
    "ballot", "walk_up", "member_desk", "no_route",
}


def _json(value):
    return json.dumps(value, separators=(",", ":"))


def upsert_registry_entry(db: Session, payload: ResortRegistryIn) -> ResortRegistryEntry:
    entry = db.scalar(select(ResortRegistryEntry).where(
        ResortRegistryEntry.resort_external_id == payload.resort_external_id
    ))
    if entry is None:
        entry = ResortRegistryEntry(resort_external_id=payload.resort_external_id, resort_name=payload.resort_name)
        db.add(entry)

    was_verified = entry.verified
    entry.resort_name = payload.resort_name
    entry.partner_name = payload.partner_name
    entry.timezone = payload.timezone
    entry.route_type = payload.route_type
    entry.relationship_status = payload.relationship_status
    entry.relationship_evidence = payload.relationship_evidence
    entry.contact_method = payload.contact_method
    entry.contact_value = payload.contact_value
    entry.operating_days = _json(payload.operating_days)
    entry.opening_time = payload.opening_time
    entry.closing_time = payload.closing_time
    entry.required_fields = _json(payload.required_fields)
    entry.eligibility_rules = _json(payload.eligibility_rules)
    entry.language = payload.language
    entry.active = payload.active
    entry.verified = payload.verified
    entry.verification_notes = payload.verification_notes
    if payload.verified and not was_verified:
        from datetime import timezone
        entry.verified_at = datetime.now(timezone.utc)
    elif not payload.verified:
        entry.verified_at = None
    db.commit()
    db.refresh(entry)
    return entry


def serialize_registry_entry(entry: ResortRegistryEntry) -> dict:
    return {
        "id": entry.id,
        "resort_external_id": entry.resort_external_id,
        "resort_name": entry.resort_name,
        "partner_name": entry.partner_name,
        "timezone": entry.timezone,
        "route_type": entry.route_type,
        "relationship_status": entry.relationship_status,
        "relationship_evidence": entry.relationship_evidence,
        "contact_method": entry.contact_method,
        "contact_value": entry.contact_value,
        "operating_days": json.loads(entry.operating_days),
        "opening_time": entry.opening_time,
        "closing_time": entry.closing_time,
        "required_fields": json.loads(entry.required_fields),
        "eligibility_rules": json.loads(entry.eligibility_rules),
        "language": entry.language,
        "active": entry.active,
        "verified": entry.verified,
        "verification_notes": entry.verification_notes,
        "verified_at": entry.verified_at,
    }


def resolve_route(db: Session, request: RouteResolveIn) -> dict:
    entry = db.scalar(select(ResortRegistryEntry).where(
        ResortRegistryEntry.resort_external_id == request.resort_external_id
    ))

    def finish(decision, reason, route_type=None, partner=None, required=None, missing=None, name=None, verified=False, operating_hours="not_evaluated", eligibility="not_evaluated"):
        db.add(RouteDecisionLog(
            resort_external_id=request.resort_external_id,
            decision=decision,
            reason=reason,
            route_type=route_type,
        ))
        db.commit()
        return {
            "resort_external_id": request.resort_external_id,
            "resort_name": name,
            "decision": decision,
            "route_type": route_type,
            "partner_name": partner,
            "required_fields": required or [],
            "missing_fields": missing or [],
            "reason": reason,
            "verified": verified,
            "checks": {"operating_hours": operating_hours, "eligibility": eligibility},
        }

    if entry is None:
        return finish("needs_registry_review", "No registry entry exists for this resort.")
    if not entry.active:
        return finish("needs_registry_review", "The registry entry is inactive.", name=entry.resort_name)
    if entry.relationship_status != "active" or not (entry.relationship_evidence or "").strip():
        reason = ("The resort/golf-partner commercial relationship is inactive."
                  if entry.relationship_status == "inactive"
                  else "The resort/golf-partner commercial relationship is unconfirmed or lacks recorded evidence; verify it before routing.")
        return finish("needs_registry_review", reason, name=entry.resort_name)
    if not entry.verified:
        return finish("needs_registry_review", "The partner route has not been verified by an authorised operator.", name=entry.resort_name)
    if entry.route_type == "no_route":
        return finish("no_route", "The verified registry entry explicitly has no supported route.", name=entry.resort_name, verified=True)

    try:
        local_time = request.requested_at.astimezone(ZoneInfo(entry.timezone))
    except (ZoneInfoNotFoundError, ValueError):
        return finish("needs_registry_review", "The registry timezone is invalid; operator review is required.", name=entry.resort_name, verified=False)

    days = json.loads(entry.operating_days)
    if local_time.strftime("%A") not in days:
        return finish("outside_operating_hours", "The requested time falls on a day when the partner desk is closed.", entry.route_type, entry.partner_name, name=entry.resort_name, verified=True, operating_hours="failed", eligibility="not_evaluated")
    if entry.opening_time and entry.closing_time:
        local_clock = local_time.strftime("%H:%M")
        if not entry.opening_time <= local_clock <= entry.closing_time:
            return finish("outside_operating_hours", "The requested time is outside the partner's configured operating hours.", entry.route_type, entry.partner_name, name=entry.resort_name, verified=True, operating_hours="failed", eligibility="not_evaluated")

    rules = json.loads(entry.eligibility_rules)
    if request.player_count is None:
        required = json.loads(entry.required_fields)
        missing = list(dict.fromkeys(["player_count", *[
            field for field in required
            if request.guest_details.get(field) in (None, "", [])
        ]]))
        return finish(
            "needs_guest_details", "Player count is required before partner eligibility can be evaluated.",
            entry.route_type, entry.partner_name, required, missing, entry.resort_name, True, operating_hours="passed", eligibility="pending"
        )
    if rules.get("member_only") and not request.guest_is_member:
        return finish("ineligible", "This partner route is restricted to members.", entry.route_type, entry.partner_name, name=entry.resort_name, verified=True, operating_hours="passed", eligibility="failed")
    if request.player_count < int(rules.get("min_players", 1)) or request.player_count > int(rules.get("max_players", 8)):
        return finish("ineligible", "The requested player count is outside the partner's configured limits.", entry.route_type, entry.partner_name, name=entry.resort_name, verified=True, operating_hours="passed", eligibility="failed")
    if rules.get("handicap_required") and not request.handicap:
        return finish("ineligible", "A handicap is required before this route can proceed.", entry.route_type, entry.partner_name, name=entry.resort_name, verified=True, operating_hours="passed", eligibility="failed")

    required = json.loads(entry.required_fields)
    missing = [field for field in required if request.guest_details.get(field) in (None, "", [])]
    return finish(
        "route_selected", "Verified route and eligibility checks passed.",
        entry.route_type, entry.partner_name, required, missing, entry.resort_name, True, operating_hours="passed", eligibility="passed"
    )
