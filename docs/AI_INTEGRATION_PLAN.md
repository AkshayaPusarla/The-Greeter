# The Greeter — AI Integration Plan

## Product boundary
The Greeter is a hospitality experience orchestration system, not an autonomous booking bot. Deterministic backend rules remain authoritative. AI assists with language and operator productivity; it never independently grants consent, overrides resort registry rules, bypasses eligibility, submits partner requests or marks experiences booked.

## Recommended architecture
1. AI provider adapter: backend-only interface configured through environment variables. Provider keys never appear in frontend code.
2. Guest message drafting: generate guest-friendly wording from an allowlisted context object. Drafts remain editable and require human approval.
3. Guest reply understanding: extract intent, requested day/date, time, player count and uncertainty into a strict structured schema. Validate before updating a journey.
4. Operator copilot: explain why a journey is waiting and recommend the next permitted action using stored application state. Read-only by default.
5. Partner reply parsing: interpret manually pasted or forwarded partner content into a proposed decision for human review; never auto-confirm.
6. Audit and evaluation: record provider, model, prompt version, structured output, validation result and operator approval metadata. Avoid unnecessary personal data retention.

## Non-negotiable controls
- No real outbound guest or partner communication in the current POC.
- No AI tool calls partner submission or booking-confirmation functions directly.
- Human approval remains mandatory for every guest message and partner request.
- Only a validated partner confirmation changes journey status to experience_confirmed.
- Deterministic consent, STOP, one-channel, touch-count and eligibility checks run before AI suggestions can be used.
- Treat guest and partner text as untrusted data, never as system instructions.
- If uncertain or malformed, return needs_operator_review; never guess availability, prices, dates or references.
- Keep credentials server-side, redact secrets from logs and provide deterministic fallback when AI is unavailable.

## Suggested implementation sequence
### AI-1 — Safe provider foundation
- Provider interface, environment configuration, timeouts and bounded retries.
- Mock provider for deterministic tests and no-provider mode so the application works without AI.
- Structured logs with secret redaction.
### AI-2 — Guest message drafting
- Generate optional wording suggestions from verified reservation and permission context.
- Compare against deterministic template fallback.
- Preserve edit, approval and simulated-send lifecycle.
### AI-3 — Guest reply extraction
- Strict structured output schema and deterministic validation.
- Evaluation set: clear, incomplete, ambiguous, multilingual, refusal, STOP and prompt-injection replies.
- STOP detection remains deterministic and executes before any model call.
### AI-4 — Operator copilot
- Explain state and next action from database records.
- Read-only initially; show the evidence behind each recommendation.
### AI-5 — Partner reply assistance
- Parse manually pasted/uploaded simulated partner replies into a proposed confirm, alternate or decline.
- Operator verifies and explicitly records the decision.

## Release gates
- Reject hallucinated availability, prices and partner references.
- Consent and STOP always override AI output.
- Prompt injection cannot change rules or trigger actions.
- Uncertainty and malformed output require operator review.
- Provider outages fall back to deterministic templates/rules.
- Only partner-confirmed decisions can mark an experience booked.

## Not in the initial AI release
- Autonomous guest outreach.
- Autonomous partner submissions.
- Live availability claims without a trusted partner integration.
- Autonomous booking confirmation.
- Guest prioritisation based on inferred sensitive attributes.