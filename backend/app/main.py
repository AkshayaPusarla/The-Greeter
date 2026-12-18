from datetime import date\nfrom fastapi import Depends, FastAPI, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from .database import Base, engine, get_db, ensure_sqlite_schema_compatibility
from .schemas import EventResult, ReservationEventIn
from .services import DuplicateEvent, ReservationNotFound, list_reservations, process_reservation_event
from .routing_models import ResortRegistryEntry, RouteDecisionLog
from .routing_schemas import ResortRegistryIn, ResortRegistryOut, RouteResolveIn, RouteDecisionOut
from .routing_service import resolve_route, serialize_registry_entry, upsert_registry_entry
from .journey_models import JourneyStatusEvent
from .journey_schemas import JourneyOut, JourneyUpdateIn, JourneyRouteResolveIn
from .journey_service import get_journey, list_journeys, update_journey, resolve_journey_route
from .outreach_models import CommunicationPreference, OutreachMessage, CommunicationAudit
from .outreach_schemas import (CommunicationPreferenceIn, CommunicationPreferenceOut,
    DraftOutreachIn, DraftFinalOutcomeIn, OutreachEditIn, ApproveOutreachIn, OutreachMessageOut)
from .outreach_service import (OutreachRuleError, get_preferences, update_preferences,
    draft_outreach, draft_final_outcome, edit_outreach, approve_outreach, simulate_send, stop_communications, list_outreach, list_communication_audit)
from .response_models import GuestResponse
from .response_schemas import GuestResponseIn, GuestResponseOut
from .response_service import GuestResponseRuleError, receive_guest_response, list_guest_responses
from .partner_models import PartnerRequest, PartnerDeskDecision
from .partner_schemas import (PartnerRequestCreateIn, PartnerRequestApproveIn,
    PartnerDeskDecisionIn, AlternateResponseIn, PartnerRequestOut)
from .reporting_service import build_report_summary\nfrom .partner_service import (PartnerWorkflowError, create_partner_request, get_partner_request,
    list_partner_requests, approve_partner_request, simulate_partner_submission,
    record_partner_decision, respond_to_alternate, list_partner_decisions)

Base.metadata.create_all(bind=engine)
ensure_sqlite_schema_compatibility(engine)
app = FastAPI(title="The Greeter API", version="0.9.0",
              description="Simulated reservation intake, deterministic routing and guest journey management for The Greeter POC.")

@app.get("/api/v1/reports/summary")\ndef get_reporting_summary(\n    from_date: date | None = Query(default=None),\n    to_date: date | None = Query(default=None),\n    db: Session = Depends(get_db),\n):\n    if from_date and to_date and from_date > to_date:\n        raise HTTPException(status_code=422, detail="from_date must be on or before to_date.")\n    return build_report_summary(db, from_date=from_date, to_date=to_date)\n\n@app.get("/api/health")
def health():
    return {"status":"ok","environment":"demo"}

@app.post("/api/v1/reservations/events", response_model=EventResult, status_code=status.HTTP_202_ACCEPTED)
def ingest_reservation_event(event: ReservationEventIn, db: Session = Depends(get_db)):
    try:
        return process_reservation_event(db, event)
    except DuplicateEvent:
        raise HTTPException(status_code=409, detail="This event has already been processed.")
    except ReservationNotFound:
        raise HTTPException(status_code=404, detail="Reservation not found for this event.")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

@app.get("/api/v1/reservations")
def get_reservations(db: Session = Depends(get_db)):
    return list_reservations(db)

@app.get("/api/v1/journeys", response_model=list[JourneyOut])
def get_guest_journeys(db: Session = Depends(get_db)):
    return list_journeys(db)

@app.get("/api/v1/journeys/{journey_id}", response_model=JourneyOut)
def get_guest_journey(journey_id: int, db: Session = Depends(get_db)):
    result = get_journey(db, journey_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Guest journey not found.")
    return result

@app.patch("/api/v1/journeys/{journey_id}", response_model=JourneyOut)
def patch_guest_journey(journey_id: int, payload: JourneyUpdateIn, db: Session = Depends(get_db)):
    result = update_journey(db, journey_id, payload)
    if result is None:
        raise HTTPException(status_code=404, detail="Guest journey not found.")
    return result

@app.get("/api/v1/resort-registry", response_model=list[ResortRegistryOut])
def get_resort_registry(db: Session = Depends(get_db)):
    entries = db.scalars(select(ResortRegistryEntry).order_by(ResortRegistryEntry.resort_name)).all()
    return [serialize_registry_entry(entry) for entry in entries]

@app.post("/api/v1/resort-registry", response_model=ResortRegistryOut, status_code=status.HTTP_201_CREATED)
def save_resort_registry_entry(payload: ResortRegistryIn, db: Session = Depends(get_db)):
    try:
        return serialize_registry_entry(upsert_registry_entry(db, payload))
    except Exception:
        db.rollback()
        raise

@app.post("/api/v1/routes/resolve", response_model=RouteDecisionOut)
def resolve_resort_route(payload: RouteResolveIn, db: Session = Depends(get_db)):
    return resolve_route(db, payload)

 
@app.post("/api/v1/journeys/{journey_id}/resolve-route", response_model=JourneyOut)
def resolve_guest_journey_route(
    journey_id: int, payload: JourneyRouteResolveIn, db: Session = Depends(get_db)
):
    result = resolve_journey_route(db, journey_id, payload)
    if result is None:
        raise HTTPException(status_code=404, detail="Guest journey not found.")
    return result


@app.get("/api/v1/journeys/{journey_id}/communication-preferences", response_model=CommunicationPreferenceOut)
def get_journey_communication_preferences(journey_id: int, db: Session = Depends(get_db)):
    result = get_preferences(db, journey_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Guest journey not found.")
    return result

@app.put("/api/v1/journeys/{journey_id}/communication-preferences", response_model=CommunicationPreferenceOut)
def put_journey_communication_preferences(journey_id: int, payload: CommunicationPreferenceIn, db: Session = Depends(get_db)):
    try:
        result = update_preferences(db, journey_id, payload)
    except OutreachRuleError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Guest journey not found.")
    return result

@app.post("/api/v1/journeys/{journey_id}/outreach/drafts", response_model=OutreachMessageOut, status_code=status.HTTP_201_CREATED)
def create_journey_outreach_draft(journey_id: int, payload: DraftOutreachIn, db: Session = Depends(get_db)):
    try:
        result = draft_outreach(db, journey_id, payload)
    except OutreachRuleError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Guest journey not found.")
    return result


@app.post("/api/v1/journeys/{journey_id}/outcome/draft", response_model=OutreachMessageOut, status_code=status.HTTP_201_CREATED)
def create_final_outcome_draft(journey_id: int, payload: DraftFinalOutcomeIn, db: Session = Depends(get_db)):
    try:
        result = draft_final_outcome(db, journey_id, payload)
    except OutreachRuleError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Guest journey not found.")
    return result

@app.get("/api/v1/journeys/{journey_id}/outreach", response_model=list[OutreachMessageOut])
def get_journey_outreach(journey_id: int, db: Session = Depends(get_db)):
    result = list_outreach(db, journey_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Guest journey not found.")
    return result

@app.patch("/api/v1/outreach/{message_id}", response_model=OutreachMessageOut)
def patch_outreach_message(message_id: int, payload: OutreachEditIn, db: Session = Depends(get_db)):
    try:
        result = edit_outreach(db, message_id, payload)
    except OutreachRuleError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Outreach message not found.")
    return result

@app.post("/api/v1/outreach/{message_id}/approve", response_model=OutreachMessageOut)
def approve_outreach_message(message_id: int, payload: ApproveOutreachIn, db: Session = Depends(get_db)):
    try:
        result = approve_outreach(db, message_id, payload)
    except OutreachRuleError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Outreach message not found.")
    return result

@app.post("/api/v1/outreach/{message_id}/simulate-send", response_model=OutreachMessageOut)
def simulate_outreach_send(message_id: int, db: Session = Depends(get_db)):
    try:
        result = simulate_send(db, message_id)
    except OutreachRuleError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Outreach message not found.")
    return result

@app.post("/api/v1/journeys/{journey_id}/stop", response_model=CommunicationPreferenceOut)
def stop_journey_communications(journey_id: int, db: Session = Depends(get_db)):
    result = stop_communications(db, journey_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Guest journey not found.")
    return result


@app.get("/api/v1/journeys/{journey_id}/communication-audit")
def get_journey_communication_audit(journey_id: int, db: Session = Depends(get_db)):
    result = list_communication_audit(db, journey_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Guest journey not found.")
    return result

 
@app.post("/api/v1/journeys/{journey_id}/responses", response_model=GuestResponseOut, status_code=status.HTTP_201_CREATED)
def post_guest_response(journey_id: int, payload: GuestResponseIn, db: Session = Depends(get_db)):
    try:
        result = receive_guest_response(db, journey_id, payload)
    except GuestResponseRuleError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Guest journey not found.")
    return result

@app.get("/api/v1/journeys/{journey_id}/responses", response_model=list[GuestResponseOut])
def get_guest_responses(journey_id: int, db: Session = Depends(get_db)):
    result = list_guest_responses(db, journey_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Guest journey not found.")
    return result

 
@app.post("/api/v1/journeys/{journey_id}/partner-requests", response_model=PartnerRequestOut, status_code=status.HTTP_201_CREATED)
def post_partner_request(journey_id: int, payload: PartnerRequestCreateIn, db: Session = Depends(get_db)):
    try:
        result = create_partner_request(db, journey_id, payload)
    except PartnerWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Guest journey not found.")
    return result

@app.get("/api/v1/journeys/{journey_id}/partner-requests", response_model=list[PartnerRequestOut])
def get_partner_requests(journey_id: int, db: Session = Depends(get_db)):
    result = list_partner_requests(db, journey_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Guest journey not found.")
    return result

@app.get("/api/v1/partner-requests/{request_id}", response_model=PartnerRequestOut)
def get_partner_request_detail(request_id: int, db: Session = Depends(get_db)):
    result = get_partner_request(db, request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Partner request not found.")
    return result

@app.post("/api/v1/partner-requests/{request_id}/approve", response_model=PartnerRequestOut)
def post_partner_request_approval(request_id: int, payload: PartnerRequestApproveIn, db: Session = Depends(get_db)):
    try:
        result = approve_partner_request(db, request_id, payload)
    except PartnerWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Partner request not found.")
    return result

@app.post("/api/v1/partner-requests/{request_id}/simulate-submit", response_model=PartnerRequestOut)
def post_partner_request_submission(request_id: int, db: Session = Depends(get_db)):
    try:
        result = simulate_partner_submission(db, request_id)
    except PartnerWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Partner request not found.")
    return result

@app.post("/api/v1/partner-requests/{request_id}/desk-decision", response_model=PartnerRequestOut)
def post_partner_desk_decision(request_id: int, payload: PartnerDeskDecisionIn, db: Session = Depends(get_db)):
    try:
        result = record_partner_decision(db, request_id, payload)
    except PartnerWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Partner request not found.")
    return result

@app.post("/api/v1/partner-requests/{request_id}/alternate-response", response_model=PartnerRequestOut)
def post_alternate_response(request_id: int, payload: AlternateResponseIn, db: Session = Depends(get_db)):
    try:
        result = respond_to_alternate(db, request_id, payload)
    except PartnerWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Partner request not found.")
    return result

@app.get("/api/v1/partner-requests/{request_id}/decisions")
def get_partner_request_decisions(request_id: int, db: Session = Depends(get_db)):
    result = list_partner_decisions(db, request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Partner request not found.")
    return result
