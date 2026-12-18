# The Greeter API

Local demo backend for reservation intake and deterministic resort-partner routing.

## Setup (PowerShell)

From the repository root, activate the existing virtual environment if available:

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
- `GET /api/v1/reservations` — list ingested reservations and journey status.
- `GET /api/v1/resort-registry` — list resort/partner registry entries.
- `POST /api/v1/resort-registry` — create or update a registry entry.
- `POST /api/v1/routes/resolve` — run deterministic route and eligibility checks.

Supported reservation events: `reservation.created`, `reservation.updated`, `reservation.cancelled`.

Supported route types: `honors_golf`, `partner_online`, `request_form`, `phone`, `email`, `ballot`, `walk_up`, `member_desk`, `no_route`.

Registry entries default to unverified. Only active, verified entries can produce a selected route. Route decisions are audited locally. All data is demo data: no live resort systems, guest communications, external forms or bookings are contacted.
