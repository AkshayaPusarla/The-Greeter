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

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

API docs: http://127.0.0.1:8000/docs

## Run backend tests

From the repository root:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m pytest -v
```

## Phase 1 backend

The backend accepts simulated reservation events, validates event types and stay dates, prevents duplicate event processing, and handles reservation creation, modification and cancellation. Data is stored in `database/the_greeter.db`.

Example payloads are in `backend/sample_events/`. All data is local demo data. No live resort systems, guest communications or bookings are contacted.
