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

 
## Phase 4 — Journey-integrated route resolution
- POST /api/v1/journeys/{journey_id}/resolve-route resolves a journey against its resort's registry entry.
- Supply the requested local date/time with an explicit UTC offset. The API uses the journey's stored player count and guest details, plus the supplied membership and handicap values.
- The deterministic routing service checks registry verification, active state, timezone, operating days/hours, configured eligibility and required guest fields.
- The full route decision is saved on the journey. Missing fields set needs_guest_details; a complete verified route sets ready_for_routing and prepare_partner_request_for_human_review.
- Registry, eligibility, closed-hours and no-route outcomes are reflected in journey status and next action.

A ready_for_routing journey is only ready for a human-reviewed next step. This endpoint does not send a partner request, open an external form, contact a desk or create a booking.

## Phase 5 — Guest outreach preparation and approval
- Communication preferences are journey-specific and default to no permission.
- Email/SMS permissions and the preferred channel are checked before drafting. A journey uses one channel only.
- Drafts are personalised with stored guest/resort data. The current safe draft composer uses deterministic templates; no external LLM provider is configured yet.
- Drafts can be edited, then explicitly approved by a named operator. Only approved drafts can be marked as simulated-sent.
- STOP is global across channels and blocks drafting, approval and simulated send. Preferences cannot re-enable a stopped journey.
- A maximum of three touches and one follow-up are enforced. Outreach actions are audit logged. No real messages are sent.

### Phase 5 endpoints
- GET/PUT /api/v1/journeys/{journey_id}/communication-preferences
- POST /api/v1/journeys/{journey_id}/outreach/drafts
- GET /api/v1/journeys/{journey_id}/outreach
- PATCH /api/v1/outreach/{message_id}
- POST /api/v1/outreach/{message_id}/approve
- POST /api/v1/outreach/{message_id}/simulate-send
- POST /api/v1/journeys/{journey_id}/stop
- GET /api/v1/journeys/{journey_id}/communication-audit

 
## Phase 6 — Simulated guest response capture
- POST /api/v1/journeys/{journey_id}/responses accepts a simulated email/SMS reply and stores it idempotently by external response ID.
- GET /api/v1/journeys/{journey_id}/responses lists the captured conversation responses.
- The deterministic interpreter recognises interested, providing-details, declined, STOP and ambiguous replies. It extracts weekday, clock time and player count when present.
- Extracted details are merged into the journey; missing preferred day, preferred time and player count are recorded. Complete interest moves the journey to ready_for_routing with next action resolve_partner_route.
- Ambiguous replies are flagged for operator review. Declines mark the experience declined. STOP globally suppresses email and SMS and closes the journey.
- When a response references an outreach message, that message must belong to the journey, have simulated_sent status and use the same channel. Duplicate response IDs are rejected.
- Response capture is simulated only. No inbox, SMS gateway, LLM, real guest communication, partner request or booking is connected. The current interpreter is deterministic rule-based parsing, not an AI model.

 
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
- POST `/api/v1/journeys/{journey_id}/outcome/draft` prepares a confirmation or decline message only after a corresponding partner desk decision is recorded.
- Confirmation messages use the partner reference and available date/time details. Decline messages explicitly state that no booking was made.
- The same explicit permission, preferred-channel, global STOP, one-channel and three-touch rules apply. Existing drafts must be resolved first.
- Edit with `PATCH /api/v1/outreach/{message_id}`, approve with `POST /api/v1/outreach/{message_id}/approve`, then use `POST /api/v1/outreach/{message_id}/simulate-send`.
- Final outcome messages are audit logged. A simulated send sets the journey next action to `outcome_communicated`; it does not send a real email or SMS.

## Phase 9 — Dashboard and reporting
- GET `/api/v1/reports/summary` returns KPIs, journey status distribution, performance by resort, route and communication channel, and the current priority queue. Optional `from_date` and `to_date` query parameters filter records by their creation/receipt date.
- Metrics are derived from local journey, guest response, partner request/decision, outreach and resort registry records. Response rate is the share of journeys with at least one captured guest response; attach rate is confirmed experiences divided by journeys in the selected period.
- The frontend Insights & reports page now reads this API, supports date filters, and displays loading/error states rather than fabricated example figures. Vite proxies `/api` requests to the local FastAPI service.
- Revenue is aggregated only when a partner-confirmed decision's details include numeric `confirmed_amount` (or `amount`) and `currency`. Totals are kept separate by currency; missing values are counted and never estimated. Simulated sends are not counted as verified message delivery.
- This is operational reporting over the POC's local records, not a live PMS, partner or payment integration.

### Phase 9 API
- GET `/api/v1/reports/summary`
- Optional query parameters: `from_date=YYYY-MM-DD`, `to_date=YYYY-MM-DD`



## Fictional demo dataset
A repeatable local seed script creates interconnected fictional records for the UI and API demonstrations:
- 9 fictional resorts and 9 resort/partner registry entries (8 verified, 1 deliberately left for registry review).
- 20 fictional guests, reservations and guest journeys with varied workflow statuses.
- Journey guest preferences, consent/channel preferences, simulated outreach and guest responses.
- Partner requests, simulated partner desk confirmations/alternates/declines, communication audit entries and revenue examples in USD.
- Contact details use reserved `.example.test` domains and fictional +1-555 numbers. No real partner or guest is contacted; no real tee time or payment is created.

Run once from the `backend` directory with the project's virtual environment active:
```powershell
python -m scripts.seed_demo_data
```
The script creates the local SQLite schema if needed and is idempotent: if `DEMO-GTR-` reservations already exist, it skips the dataset rather than duplicating it. It does not delete or overwrite existing records. To start with a clean demo database, back up any data you need and remove `database/the_greeter.db` manually before running the seed script.
