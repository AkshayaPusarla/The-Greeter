# Resort registry and handbook route model

The registry represents a configured resort/golf-course relationship and the route the guest experience follows. A row in the demo registry is not proof of a commercial agreement.

## Two separate statuses

- **Commercial relationship**: `unconfirmed`, `active`, or `inactive`. Moving a relationship to `active` requires recorded evidence (for example, an agreement reference or operator-verified source).
- **Route configuration**: `active` / `inactive` and `verified` / `unverified`. This covers the operational route details such as contact destination, local hours, required guest details and eligibility rules.

The routing service will not select a route unless the registry entry is active, the commercial relationship is active with evidence, and route details are verified. The seeded resort/partner pairings are fictional, remain `unconfirmed`, and have unverified route details.

## The nine handbook route types

| Route type | Guest / operator experience | Greeter behaviour |
|---|---|---|
| `honors_golf` | Guest receives a Hilton Honors Golf link and sees the tee sheet/payment options. | Provide one approved link, carrying stay dates and party where supported; record click and any returned confirmation. |
| `partner_online` | Guest receives the booking partner's page. | Provide one approved link, carrying stay dates and party where supported; record click and any returned confirmation. |
| `request_form` | Guest is told the request is with the desk and when to expect an answer. | Read the course form fields, prepare the lead in that order and send it to the desk; never submit the external form. |
| `phone` | Guest is told the request is with the desk and when to expect an answer. | Create a desk task with required fields, published number, resort-local hours, short script and due time. |
| `email` | Guest is told the request is with the desk and when to expect an answer. | Create a desk task with complete fields and the published email. |
| `ballot` | Guest sees the ballot and deadline; no tee time is promised. | Explain the resort's ballot in its own words, collect preferences early and remind before deadline. |
| `walk_up` | Guest is told no reservation is taken and receives the resort's guidance on good times. | Inform only; create no booking or partner desk request. |
| `member_desk` | Guest is told the request is with the hotel golf desk and when to expect an answer. | Create a desk task for the hotel's golf desk; never ask the guest for a member's login. |
| `no_route` | No guest booking action is offered until a person decides. | Flag the lead to the front desk for operator review. |

Only `request_form`, `phone`, `email`, and `member_desk` use the partner desk-request workflow. Link routes, ballot and walk-up are not generic desk submissions. `no_route` is an exception requiring front-desk review.

## Evidence and classification

The handbook says to classify by the first matching route rule, top to bottom. The resort split from the December 2026 research is explicitly unconfirmed. Therefore the fictional demo resort-to-route assignments are illustrative only and must not be shown as verified real-world partner relationships.

## Current POC boundaries

The UI now explains each route and distinguishes commercial relationship status from route verification. The backend blocks route resolution until the relationship and route configuration are verified. It also blocks generic partner desk requests for link, ballot, walk-up and no-route classifications.

Guest link delivery/click tracking, ballot preference/deadline handling, and walk-up informational closure are route-specific workflow capabilities still to be implemented. They must not be simulated as generic partner desk requests.
