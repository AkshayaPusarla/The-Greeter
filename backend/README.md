# The Greeter API

Local demo backend for reservation intake, deterministic resort-partner routing and guest journey management.

## Setup (PowerShell)
From the repository root:
```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
cd backend
python -m uvicorn app.main:app --reload
```
API docs: http://127.0.0.1:8000/docs

## Endpoints
- `GET /api/health` — demo API health check.
- `POST /api/v1/reservations/events` — ingest a simulated reservation event.
- `GET /api/v1/reservations` — list reservations and journey status.
- `GET /api/v1/journeys` — list journeys with guest, resort, reservation and next-action details.
- `GET /api/v1/journeys/{journey_id}` — retrieve one journey.
- `PATCH /api/v1/journeys/{journey_id}` — update journey status, next action, experience type and guest details.
- `GET /api/v1/resort-registry` — list resort/partner registry entries.
- `POST /api/v1/resort-registry` — create or update a registry entry.
- `POST /api/v1/routes/resolve` — run deterministic route and eligibility checks.

## Phase 3 journey lifecycle
A new reservation creates a golf journey with status `reservation_received` and next action `validate_reservation`. Guest contact details and the complete simulated reservation event are retained. Updates refresh evidence and set `reservation_updated`; cancellation sets `reservation_cancelled` and next action `close_cancelled_journey`.

Journey updates are local workflow data only. No outbound guest communication, partner requests, external forms or bookings are triggered.
