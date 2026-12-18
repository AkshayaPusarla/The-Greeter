# The Greeter API

Local demo backend for Phase 1 reservation ingestion.

## Setup (PowerShell)

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

API docs: http://127.0.0.1:8000/docs

## Endpoints

- `GET /api/health` — demo API health check.
- `POST /api/v1/reservations/events` — ingest a simulated reservation event.
- `GET /api/v1/reservations` — list ingested reservations and their journey status.

Supported event types: `reservation.created`, `reservation.updated`, `reservation.cancelled`.

All data is local demo data. No live resort systems, guest communications or bookings are contacted.
