# The Greeter — End-to-End Test Plan

All records in this plan are fictional. Guest messages and partner interactions are simulated. No real guest is contacted and no real golf slot is booked.

## 1. Prepare the demo environment
1. Pull the latest main branch.
2. Start backend and frontend in separate terminals using the root README.
3. Check GET /api/health returns status=ok.
4. In a disposable local database, run the demo seeder from the backend directory.
5. Confirm Overview, Guest Journeys, Communication Hub, Resort Registry and Insights & Reports load.
6. Back up any existing database before manually removing it. The seeder intentionally skips if its demo reservations already exist.

## 2. Happy path — partner confirms
1. Ingest a new reservation-created event with a unique event ID and reservation ID.
2. Confirm one guest journey appears.
3. Select the journey in Communication Hub.
4. Explicitly grant one communication channel and set it as preferred.
5. Create an initial message, review/edit, approve and simulate-send it.
6. Capture a simulated guest reply containing weekday, time and player count.
7. Resolve the resort route using a requested date/time inside the resort's local operating hours.
8. Confirm registry verification, operating-hours check, eligibility and required fields.
9. Create the partner request, review and approve it.
10. Simulate-submit the partner request.
11. Record partner confirmation and a reference.
12. Create, review, approve and simulate-send the final guest outcome.
13. Confirm journey status is experience_confirmed and next action is outcome_communicated.
14. Confirm audit history and reporting reflect the journey.

## 3. Alternate offer
1. Submit a partner request as above.
2. Record an alternate offer with a clear date/time.
3. Verify the journey is not booked.
4. Record guest acceptance or rejection.
5. If accepted, verify operator review and resubmission are required.
6. Submit the revised request and obtain a second partner decision.
7. Only the partner's second confirmation may mark the experience booked.

## 4. Decline paths
- Guest declines the invitation: no partner request should be submitted.
- Partner declines: no booking; final guest outcome must state that no booking was made.
- Guest rejects an alternate: no booking; final guest outcome must state that no booking was made.

## 5. Guardrails and negative tests
- Duplicate reservation event is rejected.
- Reservation update refreshes stay details and evidence.
- Reservation cancellation closes the journey.
- Missing email/SMS permission blocks drafting.
- Global STOP disables both channels and blocks future outreach.
- Mixed channels, extra follow-ups and more than three touches are blocked.
- Guest response must reference a matching simulated-sent message.
- Ambiguous guest reply requires operator review.
- Missing required guest details block route readiness.
- Inactive/unverified registry, outside hours and failed eligibility block routing.
- Partner submission before human approval is blocked.
- Partner decision before simulated submission is blocked.
- Final outcome before partner decision is blocked.
- Guest acceptance of an alternate alone never marks a booking confirmed.

## 6. Automated checks
Backend: from the backend directory run python -m pytest -v.
Frontend: from the frontend directory run npm install, then npm run build.
GitHub Actions now runs the backend tests and frontend production build on pushes and pull requests to main.

## 7. Capture evidence
Capture reservation intake, approved guest message, extracted reply, route checks, partner request, partner decision, final outcome, audit history, dashboard and report changes. If anything fails, include browser Console and terminal output.