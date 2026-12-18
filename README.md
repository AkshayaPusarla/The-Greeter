# The Greeter

A hospitality experience orchestration proof of concept.

## Repository structure

- `frontend/` — React + TypeScript + Vite user interface.
- `backend/` — FastAPI application, SQLAlchemy models, APIs and tests.
- `database/` — local SQLite database file (created automatically at runtime).

## Run the frontend (PowerShell)

```powershell
cd frontend
npm install
npm run dev
```

## Run the backend (PowerShell, in a second terminal)

From the repository root, activate the existing virtual environment if you already created it:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
cd backend
python -m uvicorn app.main:app --reload
```

API docs: http://127.0.0.1:8000/docs

## Run backend tests

From the repository root, with the virtual environment active:

```powershell
cd backend
python -m pytest -v
```

## Phase 1 — Reservation intake

The backend accepts simulated reservation events, validates event types and stay dates, prevents duplicate event processing, and handles reservation creation, modification and cancellation. Data is stored in `database/the_greeter.db`.

## Phase 2 — Resort registry and deterministic routing

- Create or update a resort/partner registry entry using `POST /api/v1/resort-registry`.
- List registry entries using `GET /api/v1/resort-registry`.
- Support all nine route types: honors golf, partner online, request form, phone, email, ballot, walk-up, member desk and no route.
- A route is never selected unless its registry entry is active and explicitly verified.
- Evaluate partner timezone, operating days/hours, player-count limits, member-only rules and handicap requirements.
- Return missing required guest details without contacting a partner.
- Record every route decision in the local audit table.
- Resolve a route using `POST /api/v1/routes/resolve`.

Example payloads are in `backend/sample_events/`. All records and results are local demo data. No live resort systems, guest communications, external forms or bookings are contacted.
