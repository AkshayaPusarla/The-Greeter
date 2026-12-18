from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy.orm import Session
from .database import Base, engine, get_db
from .schemas import EventResult, ReservationEventIn
from .services import DuplicateEvent, ReservationNotFound, list_reservations, process_reservation_event

Base.metadata.create_all(bind=engine)
app = FastAPI(title="The Greeter API", version="0.1.0", description="Simulated reservation ingestion for The Greeter POC.")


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
