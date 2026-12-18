from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from .database import Base, engine, get_db
from .schemas import EventResult, ReservationEventIn
from .services import DuplicateEvent, ReservationNotFound, list_reservations, process_reservation_event
from .routing_models import ResortRegistryEntry, RouteDecisionLog
from .routing_schemas import ResortRegistryIn, ResortRegistryOut, RouteResolveIn, RouteDecisionOut
from .routing_service import resolve_route, serialize_registry_entry, upsert_registry_entry

Base.metadata.create_all(bind=engine)
app = FastAPI(
    title="The Greeter API",
    version="0.2.0",
    description="Simulated reservation intake and deterministic resort-partner routing for The Greeter POC.",
)


@app.get("/api/health")
def health():
    return {"status": "ok", "environment": "demo"}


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


@app.get("/api/v1/resort-registry", response_model=list[ResortRegistryOut])
def get_resort_registry(db: Session = Depends(get_db)):
    entries = db.scalars(select(ResortRegistryEntry).order_by(ResortRegistryEntry.resort_name)).all()
    return [serialize_registry_entry(entry) for entry in entries]


@app.post("/api/v1/resort-registry", response_model=ResortRegistryOut, status_code=status.HTTP_201_CREATED)
def save_resort_registry_entry(payload: ResortRegistryIn, db: Session = Depends(get_db)):
    try:
        entry = upsert_registry_entry(db, payload)
        return serialize_registry_entry(entry)
    except Exception:
        db.rollback()
        raise


@app.post("/api/v1/routes/resolve", response_model=RouteDecisionOut)
def resolve_resort_route(payload: RouteResolveIn, db: Session = Depends(get_db)):
    return resolve_route(db, payload)
