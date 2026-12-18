import json
from collections import defaultdict
from datetime import date, datetime, time, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import GuestJourney
from .response_models import GuestResponse
from .partner_models import PartnerRequest, PartnerDeskDecision
from .outreach_models import OutreachMessage
from .routing_models import ResortRegistryEntry


def _in_range(value, start, end):
    if value is None:
        return False
    day = value.date() if isinstance(value, datetime) else value
    return (start is None or day >= start) and (end is None or day <= end)


def _route_for(journey, requests_by_journey):
    if requests_by_journey.get(journey.id):
        return requests_by_journey[journey.id][-1].route_type
    if journey.route_decision:
        try:
            return json.loads(journey.route_decision).get("route_type") or "unassigned"
        except (TypeError, ValueError):
            pass
    return "unassigned"


def build_report_summary(db: Session, from_date: date | None = None, to_date: date | None = None):
    journeys = [j for j in db.scalars(select(GuestJourney)).all()
                if _in_range(j.created_at, from_date, to_date)]
    journey_ids = {j.id for j in journeys}
    responses = [r for r in db.scalars(select(GuestResponse)).all()
                 if r.journey_id in journey_ids and _in_range(r.created_at, from_date, to_date)]
    requests = [r for r in db.scalars(select(PartnerRequest)).all()
                if r.journey_id in journey_ids and _in_range(r.created_at, from_date, to_date)]
    messages = [m for m in db.scalars(select(OutreachMessage)).all()
                if m.journey_id in journey_ids and _in_range(m.created_at, from_date, to_date)]

    requests_by_journey = defaultdict(list)
    for request in requests:
        requests_by_journey[request.journey_id].append(request)
    decisions_by_request = defaultdict(list)
    request_ids = {r.id for r in requests}
    for decision in db.scalars(select(PartnerDeskDecision)).all():
        if decision.partner_request_id in request_ids and _in_range(decision.created_at, from_date, to_date):
            decisions_by_request[decision.partner_request_id].append(decision)

    total = len(journeys)
    confirmed = sum(j.status == "experience_confirmed" for j in journeys)
    declined = sum(j.status == "experience_declined" for j in journeys)
    cancelled = sum(j.status in ("reservation_cancelled", "closed") for j in journeys)
    responded_ids = {r.journey_id for r in responses}
    active = total - confirmed - declined - cancelled
    response_rate = round(len(responded_ids) / total * 100, 1) if total else 0.0
    attach_rate = round(confirmed / total * 100, 1) if total else 0.0

    status_counts = defaultdict(int)
    resort_rows = {}
    for journey in journeys:
        status_counts[journey.status] += 1
        resort = journey.reservation.resort.name
        row = resort_rows.setdefault(resort, {"resort": resort, "journeys": 0,
            "responses": 0, "confirmed": 0, "declined": 0})
        row["journeys"] += 1
        row["confirmed"] += journey.status == "experience_confirmed"
        row["declined"] += journey.status == "experience_declined"
        row["responses"] += journey.id in responded_ids

    route_rows = defaultdict(lambda: {"route_type": "", "requests": 0, "confirmed": 0, "declined": 0})
    for journey in journeys:
        route = _route_for(journey, requests_by_journey)
        row = route_rows[route]
        row["route_type"] = route
        row["requests"] += len(requests_by_journey.get(journey.id, []))
        for request in requests_by_journey.get(journey.id, []):
            decisions = sorted(decisions_by_request.get(request.id, []),
                               key=lambda x: (x.created_at, x.id))
            if decisions:
                latest = decisions[-1].decision
                row["confirmed"] += latest == "confirm"
                row["declined"] += latest == "decline"

    channel_rows = defaultdict(lambda: {"channel": "", "messages": 0, "simulated_sent": 0, "responses": 0})
    responses_by_channel = defaultdict(int)
    for response in responses:
        responses_by_channel[response.channel] += 1
    for message in messages:
        row = channel_rows[message.channel]
        row["channel"] = message.channel
        row["messages"] += 1
        row["simulated_sent"] += message.status == "simulated_sent"
    for channel, count in responses_by_channel.items():
        channel_rows[channel]["channel"] = channel
        channel_rows[channel]["responses"] = count

    queue = []
    for journey in sorted(journeys, key=lambda x: x.updated_at or x.created_at, reverse=True):
        if journey.status not in ("experience_confirmed", "experience_declined", "reservation_cancelled", "closed"):
            queue.append({
                "journey_id": journey.id,
                "guest_name": journey.reservation.guest.full_name,
                "resort_name": journey.reservation.resort.name,
                "status": journey.status,
                "next_action": journey.next_action,
                "updated_at": journey.updated_at,
            })
    revenue_totals = defaultdict(float)
    confirmed_requests = 0
    revenue_records = 0
    for journey in journeys:
        for request in requests_by_journey.get(journey.id, []):
            decisions = sorted(decisions_by_request.get(request.id, []),
                               key=lambda x: (x.created_at, x.id))
            if not decisions or decisions[-1].decision != "confirm":
                continue
            confirmed_requests += 1
            try:
                details = json.loads(decisions[-1].details or "{}")
                amount = details.get("confirmed_amount", details.get("amount"))
                currency = details.get("currency")
                if amount is None or not currency:
                    continue
                numeric_amount = float(amount)
                if numeric_amount < 0:
                    continue
                revenue_totals[str(currency).upper()] += numeric_amount
                revenue_records += 1
            except (TypeError, ValueError):
                continue
    revenue_available = revenue_records > 0
    revenue_by_currency = [
        {"currency": currency, "amount": round(amount, 2)}
        for currency, amount in sorted(revenue_totals.items())
    ]
    single_currency = len(revenue_by_currency) == 1
    registry_entries = db.scalars(select(ResortRegistryEntry)).all()
    return {
        "period": {"from_date": from_date, "to_date": to_date},
        "generated_at": datetime.now(timezone.utc),
        "kpis": {
            "total_journeys": total,
            "active_journeys": active,
            "guest_responded_journeys": len(responded_ids),
            "guest_responses": len(responses),
            "response_rate_percent": response_rate,
            "partner_requests": len(requests),
            "confirmed_experiences": confirmed,
            "declined_experiences": declined,
            "attach_rate_percent": attach_rate,
            "cancelled_or_closed": cancelled,
            "verified_resorts": sum(bool(x.active and x.verified) for x in registry_entries),
            "total_resort_registry_entries": len(registry_entries),
        },
        "journeys_by_status": [{"status": key, "count": value} for key, value in sorted(status_counts.items())],
        "performance_by_resort": sorted(resort_rows.values(), key=lambda x: x["resort"].lower()),
        "performance_by_route": sorted(route_rows.values(), key=lambda x: x["route_type"]),
        "performance_by_channel": sorted(channel_rows.values(), key=lambda x: x["channel"]),
        "priority_queue": queue[:20],
        "revenue": {
            "available": revenue_available,
            "amount": revenue_by_currency[0]["amount"] if single_currency else None,
            "currency": revenue_by_currency[0]["currency"] if single_currency else None,
            "totals_by_currency": revenue_by_currency,
            "confirmed_requests": confirmed_requests,
            "requests_with_amount": revenue_records,
            "missing_amounts": confirmed_requests - revenue_records,
            "reason": None if revenue_available else "Revenue is unavailable until a partner-confirmed decision includes confirmed_amount and currency in its details."
        },
    }
