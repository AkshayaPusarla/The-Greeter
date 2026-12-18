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
From the repository root:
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
Accept simulated reservation events, validate event types and stay dates, prevent duplicate processing, and handle reservation creation, modification and cancellation.

## Phase 2 — Resort registry and deterministic routing
Maintain resort and golf-partner registry records with separate commercial relationship status and route-configuration verification. The nine handbook route types are retained exactly. A route can be selected only when the registry entry is active, the commercial relationship is explicitly active with recorded evidence, and the route details are verified. These are separate checks. The handbook route types describe what happens next: link routes (Honors Golf/partner online), request-form desk preparation, phone/email/member-desk tasks, ballot information and preference collection, walk-up information only, or front-desk review when no route exists. The service checks timezone, operating days/hours, player limits, member-only rules and handicap requirements, returns missing required guest details, and audits every route decision.

## Phase 3 — Guest journey / lead management
Each new reservation creates one golf journey, prefilled with guest contact details and the full simulated reservation event as evidence. Journeys track status, experience type, missing fields, next action and latest source event. Reservation updates refresh the evidence; cancellation marks the journey for closure. Journey list, detail and update APIs are available.

All data is local demo data. No real guest communication, live partner requests, external forms or bookings occur.

 
## Phase 4 — Journey-integrated route resolution
Resolve each journey against its resort's verified partner registry. Route outcomes, missing guest details, eligibility and operating-hour checks are stored on the journey with a deterministic next action. A complete route becomes ready for human review; no partner communication or booking is performed.

## Phase 5 — Guest outreach preparation and approval

- Communication permissions default to denied; email and SMS must be explicitly enabled for each journey.
- The guest's preferred channel is enforced. A journey cannot mix channels.
- Outreach drafts are personalised from the journey's guest and resort details. The current draft composer uses a deterministic safe template; an external LLM provider is not configured in this POC yet.
- Operators can edit drafts and must explicitly approve them before the simulated-send endpoint can run.
- Global STOP disables both channels and blocks future drafting, approval and simulated sending. STOP cannot be reversed through the preferences endpoint.
- The workflow enforces a maximum of three touches and at most one follow-up. Drafts, edits, approvals, STOP and simulated sends are audit logged.
- All sending is simulated locally. No real guest messages are sent.

### Phase 5 API
- GET/PUT /api/v1/journeys/{journey_id}/communication-preferences
- POST /api/v1/journeys/{journey_id}/outreach/drafts
- GET /api/v1/journeys/{journey_id}/outreach
- PATCH /api/v1/outreach/{message_id}
- POST /api/v1/outreach/{message_id}/approve
- POST /api/v1/outreach/{message_id}/simulate-send
- POST /api/v1/journeys/{journey_id}/stop
- GET /api/v1/journeys/{journey_id}/communication-audit

 
## Phase 6 — Guest response capture and interpretation
- Simulated inbound email/SMS responses are stored against a journey and deduplicated by response ID.
- A deterministic interpreter identifies interested, providing-details, declined, STOP and ambiguous replies, and extracts weekday, time and player count.
- Journey details and missing fields are updated. Complete interest advances to route resolution; incomplete replies request missing details; ambiguous replies require operator review.
- STOP globally suppresses both channels. Referenced outreach messages must be simulated-sent and match the response channel.
- This is rule-based demo parsing only: no real inbox/SMS integration, external LLM, partner request or booking is connected.

### Phase 6 API
- POST /api/v1/journeys/{journey_id}/responses
- GET /api/v1/journeys/{journey_id}/responses

 
## Phase 7 — Partner request and desk decision workflow
- A partner request can be prepared only for a journey with a verified, eligible route and no missing required guest fields. The request snapshots guest, stay, experience, requested time, route and partner contact details.
- A human operator must approve the draft before simulated submission. Submission only changes local demo state; it does not contact a partner, open a real form, send email or make a booking.
- A simulated partner desk can return confirm, alternate or decline only after submission. Every desk decision is retained in decision history and communication audit.
- Only a partner desk confirmation changes the journey to experience_confirmed. A guest saying yes or accepting an alternate is not a booking confirmation.
- An alternate offer requires details and guest acceptance/rejection. Acceptance moves the request to alternate_accepted and requires operator review before simulated resubmission; the partner must confirm again before the journey is confirmed.
- All requests and decisions are simulated demo records. No real partner integration or live tee-sheet is connected.

### Phase 7 API
- POST /api/v1/journeys/{journey_id}/partner-requests
- GET /api/v1/journeys/{journey_id}/partner-requests
- GET /api/v1/partner-requests/{request_id}
- POST /api/v1/partner-requests/{request_id}/approve
- POST /api/v1/partner-requests/{request_id}/simulate-submit
- POST /api/v1/partner-requests/{request_id}/desk-decision
- POST /api/v1/partner-requests/{request_id}/alternate-response
- GET /api/v1/partner-requests/{request_id}/decisions

## Phase 8 — Final guest outcome communication
- After a recorded partner confirmation or decline, an operator can prepare a final guest outcome message using the partner decision and reference. Confirmations include available date/time details; declines explicitly state that no booking was made.
- Final outcome drafts require the same explicit channel permission and preferred-channel checks as other outreach. Global STOP, the one-channel rule, unresolved-draft rule and three-touch maximum remain enforced.
- Operators can edit and must approve the message before simulated sending. A simulated final send updates the journey next action to `outcome_communicated` and is audit logged.
- Only a recorded partner confirmation can produce confirmed-booking wording. A declined or rejected alternate outcome cannot be presented as a booking. No real guest communication is sent.

### Phase 8 API
- POST /api/v1/journeys/{journey_id}/outcome/draft
- Reuses PATCH /api/v1/outreach/{message_id}, POST /api/v1/outreach/{message_id}/approve, POST /api/v1/outreach/{message_id}/simulate-send and GET /api/v1/journeys/{journey_id}/communication-audit

## Phase 9 — Dashboard and reporting
- GET `/api/v1/reports/summary` returns KPIs, journey status distribution, performance by resort, route and communication channel, and the current priority queue. Optional `from_date` and `to_date` query parameters filter records by their creation/receipt date.
- Metrics are derived from local journey, guest response, partner request/decision, outreach and resort registry records. Response rate is the share of journeys with at least one captured guest response; attach rate is confirmed experiences divided by journeys in the selected period.
- The frontend Insights & reports page now reads this API, supports date filters, and displays loading/error states rather than fabricated example figures. Vite proxies `/api` requests to the local FastAPI service.
- Revenue is aggregated only when a partner-confirmed decision's details include numeric `confirmed_amount` (or `amount`) and `currency`. Totals are kept separate by currency; missing values are counted and never estimated. Simulated sends are not counted as verified message delivery.
- This is operational reporting over the POC's local records, not a live PMS, partner or payment integration.

### Phase 9 API
- GET `/api/v1/reports/summary`
- Optional query parameters: `from_date=YYYY-MM-DD`, `to_date=YYYY-MM-DD`



## Seed the local demo database
From the repository root, activate the virtual environment and run the backend seeder:
```powershell
.\.venv\Scripts\Activate.ps1
cd backend
python -m scripts.seed_demo_data
```
This creates 9 fictional resorts and registry entries, all with unconfirmed commercial relationships and unverified route details pending evidence, plus 20 guests/reservations/journeys, and linked demo communication preferences, outreach, guest responses, partner requests, desk decisions and audit history. Eight registry entries are verified; one is intentionally left for review. Demo contacts use `.example.test` and reserved fictional phone numbers. No real guest or partner is contacted and no real booking or payment is made.

The seed script is idempotent: it skips if `DEMO-GTR-` reservations already exist and does not overwrite existing data. To reseed from scratch, back up anything needed and manually remove `database/the_greeter.db` before running it again.


## Phase 10.1 — Frontend integration: Guest Journeys and Resort Registry
- Guest Journeys and the fulfilment queue now fetch their journey list from `GET /api/v1/journeys`; the journey list and summary counts are derived from the local database records.
- The selected journey panel displays persisted guest preferences, player count, route and next action.
- Resort Registry fetches `GET /api/v1/resort-registry` and displays configured resort/partner names, handbook route behaviour, commercial relationship status, route verification, timezone and evidence. Demo pairings are explicitly marked unconfirmed.
- Both modules show backend loading and connection-error states. No real guest or partner actions are performed by this integration step.
- The Overview, Guest Journeys, Fulfilment Queue, Communication Hub, Resort Registry and Insights & Reports are integrated with the local backend. All guest/partner communications and booking outcomes remain simulated.


## Frontend workflow integration

The Communication Hub now uses the existing backend APIs to manage the simulated guest workflow for a selected journey:

- Configure email/SMS permissions and preferred channel; apply global STOP.
- Create, edit, approve and simulate-send initial or follow-up guest messages.
- Capture simulated guest replies and display interpreted intent, extracted details and missing fields.
- Resolve the resort route, prepare and approve a partner request, and simulate submission.
- Record simulated partner confirmation, alternate offer or decline; record guest acceptance/rejection of an alternate.
- Prepare and approve final outcome messages only after a partner decision; view partner decisions and communication audit events.
- Overview KPIs and guest journey lists load from the local backend; Insights & Reports remains connected to the reporting endpoint.

All communication and partner actions are simulated. No real email/SMS is sent and no live golf reservation is created. Start the backend and frontend as described above, then use the Communication Hub to operate a journey end to end. The partner request requires a matching active, verified resort registry entry and complete required guest details.


## Quality checks and test plans

- GitHub Actions runs the backend pytest suite and frontend production build for pushes and pull requests to main.
- A full backend happy-path integration test covers reservation intake through partner confirmation and final guest outcome.
- Manual scenario checklist: [docs/END_TO_END_TEST_PLAN.md](docs/END_TO_END_TEST_PLAN.md).
- Future AI architecture and safety plan: [docs/AI_INTEGRATION_PLAN.md](docs/AI_INTEGRATION_PLAN.md).

## Current scope and AI roadmap

The current release is deterministic and human-controlled. It does not call an LLM. Future AI work is planned as optional assistance for guest message drafts, guest reply extraction, operator explanations and proposed partner reply parsing. Consent, STOP, route eligibility, operator approvals and partner confirmation remain deterministic backend controls. See the AI integration plan before adding a provider or API key.


## Registry and route semantics

See [docs/REGISTRY_AND_ROUTE_MODEL.md](docs/REGISTRY_AND_ROUTE_MODEL.md) for the handbook's nine route types, the distinction between commercial relationship evidence and route verification, and the route-specific POC boundaries.
