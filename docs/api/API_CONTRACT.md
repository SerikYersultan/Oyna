# Oyna 2.0 — API contract v1 (proposed)

This agreement is derived from revised TSIS 6–7 §§2–4 and §10. It resolves implementation details not specified there; review with frontend/backend before coding. It is not an implemented or validated OpenAPI specification.

## Conventions
Base `/api/v1`, JSON, UTF-8, same-origin cookie sessions. Fetch CSRF token before first unsafe request, send `X-CSRFToken`, use credentials same-origin. POST/PATCH/DELETE require CSRF even for anonymous registration/login (explicit Django protection). GET is read-only; never changes booking/payment state. ISO 8601 UTC timestamps; UI displays Asia/Almaty. Integer KZT; all prices and identities calculated/verified server-side. UUIDs in production examples; `<id>` placeholders represent route parameters. Paginated lists return `{ "count": 20, "next": null, "previous": null, "results": [...] }`; default page_size 20, max 100; stable order by id tie-breaker. Public responses exclude private owner/player details. Unsafe operations with idempotency require `Idempotency-Key` (UUID recommended). Scope per actor+operation; same key/hash returns original successful response, different hash 409. API client must refresh relevant queries after mutation.

### HTTP errors

```json
{"error":{"code":"SLOT_CONFLICT","message":"This time is no longer available.","fields":{},"request_id":"req-123"}}
```

| HTTP | Meaning / example codes |
|---|---|
| 400 | `VALIDATION_ERROR`, `INVALID_CUTOFF`, `INVALID_PRICE`, `MISSING_IDEMPOTENCY_KEY` |
| 401 | `AUTH_REQUIRED`, `INVALID_CREDENTIALS` (custom DRF exception mapping, if needed) |
| 403 | `FORBIDDEN`, `OWNER_NOT_APPROVED`, `CSRF_FAILED` |
| 404 | `NOT_FOUND` for missing/hidden/other user's private resource |
| 409 | `EMAIL_EXISTS`, `SLOT_CONFLICT`, `CAPACITY_FULL`, `MATCH_CLOSED`, `CANCELLATION_TOO_LATE`, `IDEMPOTENCY_CONFLICT`, `INVALID_TRANSITION` |
| 429 | `RATE_LIMITED` |
| 500/503 | `INTERNAL_ERROR`, `SERVICE_UNAVAILABLE`; generic response, detailed server logs only |

## Sprint 1 — US-01, US-02

| Method and path | Access | Request | Success |
|---|---|---|---|
| GET `/auth/csrf/` | Public | — | 200 CSRF cookie set, `{csrfToken: string}` |
| POST `/auth/register/` | Anonymous | email, password, display_name, role PLAYER or OWNER (default PLAYER) | 201 user; session not automatically created; OWNER pending |
| POST `/auth/login/` | Anonymous | email, password | 200 user + session cookie; rotate CSRF token |
| POST `/auth/logout/` | Authenticated | — | 204 session invalidated |
| GET `/auth/me/` | Authenticated | — | 200 user; 401 if missing session |
| GET `/cities/` | Public | — | 200 city list |
| GET `/sports/` | Public | — | 200 sport list |
| GET `/facilities/` | Public | page, page_size | 200 paginated visible facilities |
| GET `/health/` | Public | — | 200 `{status:"ok"}` if app/DB reachable; no configuration details |

Proposed validation: case-normalized email, valid address format, Django password validators; display name trimmed 1–80 chars. Reject ADMIN or unauthorized role/owner-status fields. Register and log in are separate requests (US-01 combined journey). Seed 20 sample venues with a dedicated approved demo owner; no dependence on admin screens in S1. Account response:

```json
{"id":"11111111-1111-4111-8111-111111111111","email":"player1@example.test","display_name":"Demo Player","role":"PLAYER","owner_status":null}
```

Facility summary example:

```json
{"id":"22222222-2222-4222-8222-222222222222","name":"Sample Football Field 01","city":{"slug":"almaty","name":"Almaty"},"sports":[{"slug":"football","name":"Football"}],"address":"Illustrative demo address","hourly_price_kzt":10000,"cover_photo_url":null,"is_sample":true}
```

## Sprint 2 — US-03, US-04, US-05, US-09

| Method and path | Access | Request | Success |
|---|---|---|---|
| GET `/facilities/` | Public | city, sport, min_price_kzt, max_price_kzt, q, date, available, sort, page, page_size | 200 matching visible records, inclusive max |
| GET `/facilities/<id>/` | Public | — | 200 summary + description, ordered photos, amenities, working hours and optional coordinates |
| GET `/facilities/<id>/availability/` | Public | date=YYYY-MM-DD in Almaty | 200 slots and private availability |
| GET `/owner/facilities/` | Owner incl. pending | — | 200 own venues incl. drafts |
| POST `/owner/facilities/` | Owner incl. pending | name, city_id, sport_ids, address, description, hourly_price_kzt, optional coordinates, amenities, working hours and is_active | 201 draft, not public |
| GET `/owner/facilities/<id>/` | Own owner | — | 200 own venue including verification status and latest review reason |
| GET `/owner/facilities/<id>/schedule/` | Own owner | date=YYYY-MM-DD | 200 owner schedule with withdrawn slots, price overrides and manual blocks |
| PATCH `/owner/facilities/<id>/` | Own owner | editable fields only | 200; verified material edits require review; reject edits conflicting with active claims |
| POST `/owner/facilities/<id>/slots/` | Approved owner, approved venue | starts_at, ends_at, optional price override | 201 published slot |
| PATCH `/owner/slots/<id>/` | Own approved owner | published flag or valid interval/price | 200 or 409 if active claim affected |
| POST `/owner/facilities/<id>/blocks/` | Own approved owner | starts_at, ends_at, optional slot_id, reason | 201 active OWNER_BLOCK; idempotency required |
| DELETE `/owner/blocks/<id>/` | Own approved owner | — | 204 release only own block |
| GET `/admin/owners/` | Admin | status | 200 pending/approved/rejected queue |
| POST `/admin/owners/<id>/decision/` | Admin | decision APPROVED or REJECTED, reason | 200 owner state |
| GET `/admin/facilities/` | Admin | verification_status | 200 queue |
| POST `/admin/facilities/<id>/decision/` | Admin | decision APPROVED or REJECTED, reason | 200 venue state; owner approved before venue approval |

Availability sample (example date, not real opening hours):

```json
{"facility_id":"22222222-2222-4222-8222-222222222222","date":"2026-12-15","timezone":"Asia/Almaty","slots":[{"id":"33333333-3333-4333-8333-333333333333","starts_at":"2026-12-15T13:00:00Z","ends_at":"2026-12-15T14:00:00Z","total_price_kzt":10000,"availability":"AVAILABLE","bookable":true},{"id":"44444444-4444-4444-8444-444444444444","starts_at":"2026-12-15T14:00:00Z","ends_at":"2026-12-15T15:00:00Z","total_price_kzt":10000,"availability":"MATCH_HOLD","bookable":false}]}
```

### Sprint 2 implementation details

- City and sport filters use slugs. The lookup endpoints also return numeric `id` fields for owner forms. Public catalog summaries keep the original nested slug/name shape. Price bounds are inclusive. `q` searches name and address case-insensitively. Sorting supports `recommended` (ID order), `price_asc`, `price_desc`, and `name`, with an ID tie-breaker. Filters and sorting execute before pagination.
- `date` uses YYYY-MM-DD in Almaty. With a date, matching venues must have at least one upcoming published slot that day. `available=true` requires an unclaimed slot. `available=false` requires upcoming published slots with all of them claimed. Availability requires a date. Public and owner calendars accept today or a future date.
- `opens_at` and `closes_at` use local HH:MM. The venue has one daily hours window, default 09:00–22:00. Slot and block start/end timestamps require an explicit offset and whole minutes. Intervals must begin in the future and fit within one Almaty calendar day and the venue's hours. Slot `price_override_kzt` is an hourly rate. The calendar returns integer `total_price_kzt` for the slot duration, rounded half up.
- Venue updates that change material fields move the listing to pending review. Edits with ongoing or future active claims return `409 SLOT_CONFLICT`. A working-hours edit also conflicts if it would strand a future published slot. New drafts can be edited by their owner, and the current approval of both venue and owner is required to publish slots or add blocks. Block release is available to the approved owning account even if the venue is hidden. Only manual blocks can be released here.
- Block creation requires an `Idempotency-Key`. Requests with the same key and normalized content replay the original response. Conflicting reuse returns `409 IDEMPOTENCY_CONFLICT`. A provided slot ID must refer to the same venue and exact interval. Manual interval blocks can also be created independently of slots.
- Unknown or non-owned private resources return 404. Wrong roles return 403 and anonymous private reads return 401. Approval prerequisite denials use `OWNER_NOT_APPROVED` or `FACILITY_NOT_APPROVED`. Admin rejections require a reason. Public calendar rows expose state without claim IDs, reasons or account data.

Allowed availability values AVAILABLE, BOOKED, OWNER_BLOCK, MATCH_HOLD, PAST (unpublished omitted for public). If several claims affect an offered interval, use a deterministic priority and `bookable=false`; never expose customer identity. Reject invalid date, negative price, invalid interval, foreign owner writes. A reapproval policy for material facility edits is proposed; preserve existing bookings and history.

## Sprint 3 — US-06, US-07, US-08

| Method and path | Access | Request | Success |
|---|---|---|---|
| POST `/bookings/` | Player | slot_id; optional expected_total_price_kzt | 201 booking; idempotency required; server rechecks price/claim |
| GET `/bookings/` | Player | status, period, page, page_size | 200 only own private and eligible group bookings; includes cancelled |
| GET `/bookings/<id>/` | Player | — | 200 own booking or confirmed group participation |
| POST `/bookings/<id>/cancel/` | Private booking player | — | 200 cancelled; idempotency required |
| GET `/owner/bookings/` | Approved owner | facility_id, date, status, period, page, page_size | 200 only bookings at own venues; minimum necessary participant data |

Booking request:

```json
{"slot_id":"33333333-3333-4333-8333-333333333333","expected_total_price_kzt":10000}
```

Response (server snapshots exact times/price; UI does not supply status/user):

```json
{"id":"55555555-5555-4555-8555-555555555555","type":"PRIVATE","status":"CONFIRMED","facility_id":"22222222-2222-4222-8222-222222222222","slot_id":"33333333-3333-4333-8333-333333333333","starts_at":"2026-12-15T13:00:00Z","ends_at":"2026-12-15T14:00:00Z","total_price_kzt":10000,"can_cancel":true}
```

### Sprint 3 implementation details

- Reservation and cancellation require `Idempotency-Key` and CSRF. Create accepts only `slot_id` and optional `expected_total_price_kzt`. Cancel accepts an empty object. The authenticated Player supplies the identity.
- HTTP 409 `PRICE_CHANGED` returns the current total in `error.fields.total_price_kzt` as a one-element array containing a decimal integer string. The total is computed from the server’s hourly rate or slot override and duration, using half-up integer KZT rounding. Checkout prompts for explicit confirmation of a changed quote.
- Same-slot and other overlapping active claims return HTTP 409 `SLOT_CONFLICT`. Adjacent ranges are valid. A withdrawn slot also returns `SLOT_CONFLICT`. Past starts and intervals outside venue working hours return HTTP 400. Missing slots or hidden facilities return HTTP 404.
- Reservations add `duration_minutes`, `created_at`, `cancelled_at`, `cancel_until`, `period`, and a venue snapshot under `facility` with `name`, `address`, `city`, `cover_photo_url` and `is_sample`. UTC timestamps use a trailing `Z`. The server’s clock controls `can_cancel` and the derived history period.
- `status` supports `CONFIRMED` and `CANCELLED`. The optional `period` filter supports `upcoming` for confirmed sessions whose end is still in the future, `completed` for confirmed sessions at or after their end time, and `cancelled` for cancelled records. An in-progress session remains under Upcoming until it ends. Completion is a read-derived label and does not change stored status.
- Exactly two hours before kickoff is still eligible. Later cancellation returns HTTP 409 `CANCELLATION_TOO_LATE`. Cancelling a cancelled reservation returns the same cancelled record. A successful key replay returns the original response, including if the booking was later cancelled. The detail endpoint returns its current state.
- Players cannot retrieve or cancel other players’ reservations. Approved owners can list reservations at their own facilities. The owner view exposes only the player display name, sets `can_cancel` to false, and returns HTTP 404 for a foreign venue filter. Its `date` filter uses the scheduled start in Almaty, and accepts historical dates.
- Sprint 4 adds group reservations to player history and detail. Only paid participants can see them. Group cancellation returns 409 INVALID_TRANSITION for an eligible participant.

## Sprint 4 — US-10, US-11, US-12

| Method and path | Access | Request | Success |
|---|---|---|---|
| GET `/matches/` | Public | city, date, facility_id, page, page_size | 200 visible open future matches with capacity counts |
| GET `/matches/<id>/` | Public if open and visible; participants/owner can see own closed match | — | 200 match state |
| POST `/owner/matches/` | Own approved owner | slot_id, cutoff_at, total_price_kzt, optional title | 201 OPEN + exclusive hold; idempotency required |
| GET `/owner/matches/` | Approved owner | status, page, page_size | 200 own matches and aggregate counts |
| POST `/matches/<id>/join/` | Player | — | 201 participation + mock intent; existing join returns 200; idempotency required |
| POST `/matches/<id>/leave/` | Own participant | — | 200 RELEASED; idempotency required |
| GET `/me/participations/` | Player | status, match_id, page, page_size | 200 own participations |
| GET `/payments/<id>/` | Paying player | — | 200 own mock intent/status |
| POST `/payments/<id>/simulate/` | Paying player, mock mode enabled | outcome SUCCESS or FAILED, event_key | 200 payment/participation/match state; idempotency required; never accept amount from client |

Expiry and settlement are internal transactional services (called by last payment and scheduled `expire_matches` command), not public mutation endpoints. No external payment callbacks or card fields. Use test-only simulation environment flag; show a persistent mock banner.

Publish request:

```json
{"slot_id":"33333333-3333-4333-8333-333333333333","cutoff_at":"2026-12-15T12:30:00Z","total_price_kzt":10000}
```

Public match response example:

```json
{"id":"66666666-6666-4666-8666-666666666666","facility_id":"22222222-2222-4222-8222-222222222222","starts_at":"2026-12-15T13:00:00Z","ends_at":"2026-12-15T14:00:00Z","cutoff_at":"2026-12-15T12:30:00Z","status":"OPEN","capacity":10,"minimum_players":10,"held_count":8,"paid_count":7,"price_per_player_kzt":1000,"total_price_kzt":10000,"payment_mode":"MOCK"}
```

Join response includes participation_id, participation_status PENDING_PAYMENT, payment_id, amount_kzt, payment_status PENDING, updated counts and match status. Payment simulation success returns payment_status SUCCESS (or REFUNDED for late success), participation_status and match_status, optional booking_id when confirmed. On expired match or released participation, never resurrect the reservation; apply late-event rules from architecture. Repeated event key must produce no additional ledger event; reject inconsistent key reuse. No client-set capacity, paid count, payer id or status. Match becomes CONFIRMED atomically with exactly one group booking when 10 active paid before cutoff. Incomplete match expires and releases hold; refund successful mock events once.

### Sprint 4 implementation details

- Match lists, owner lists and personal participation history use the standard pagination envelope. Discovery lists approved, visible facilities' OPEN matches with a future cutoff and may filter by facility UUID, city slug and Almaty kickoff date. A closed detail is available to its owner and past or current participants. Public responses contain aggregate counts and no player identities.
- Match detail adds venue name and city, a sample flag, optional owner review flag on the owner list, server time, remaining places and whether cutoff allows joins. A full OPEN match still allows its own participants to view or release their places. The player view reads personal history separately.
- Publication is limited to published 60-minute football slots. The positive total must divide into ten integer shares and the cutoff must be timezone-aware, in the future and strictly before kickoff. The API stores the total and its ten equal shares.
- Join, leave, publication and payment simulation require CSRF and an `Idempotency-Key`. Retrying a successful key returns its stored status and response. An active rejoin with a new key returns 200 and the existing intent while registration is open. Creation and new joins return 201.
- The payer must own the requested intent. User event keys use up to 128 letters, digits, periods, underscores or hyphens. Reusing a key with a different intent or outcome returns 409 `IDEMPOTENCY_CONFLICT`. Identical event replays create no new ledger rows and can return current state with a new request key. A pending intent at expiry becomes FAILED with reason EXPIRED. A late success for that intent records success followed by one refund, with the participation remaining released. A simulated failure is terminal.
- Simulation is gated by `OYNA_MOCK_PAYMENTS=1`; otherwise simulation returns 403 `MOCK_DISABLED`. The checkout uses mock outcomes and collects no card details. A confirmed group booking has type GROUP, ties to the match and has `can_cancel: false`.

## Contract testing and frontend behavior
- API client is centralized; types mirror response schemas; no direct browser DB access. CSRF refresh after login, session bootstrap with `/auth/me/`; logout clears cached private data.
- Public query filters are encoded in URLs. Loading, empty, validation, unauthorized, network and 409 conflict states must be distinguishable; reload calendar after conflict.
- Display all dates in Almaty time; store UTC; no floating-point price multiplication in UI. For mock payment show "No real money will be charged".
- Backend tests assert response codes, persisted state and side-effect count; frontend integration tests assert rendering and handling of error codes. Update contract through reviewed change record before altering an endpoint.

## Sprint 5 — Community, private reservation splits and tariffs

All paths below are relative to `/api/v1`. Session authentication, CSRF, pagination and the error envelope follow the existing contract. Lists marked paginated use `count`, `next`, `previous` and `results`.

### Community

| Method and path | Actor | Request / result |
|---|---|---|
| GET `/community/players/`, `/community/teams/` | Public | Paginated directory. Optional `q`, `city`, `sport`, `level`, `availability`, `page`, `page_size`. City and sport use slugs. |
| GET `/community/players/{id}/` | Public | Published profile. Hidden profiles return 404. |
| GET, PUT `/community/players/me/` | Player | Read and replace own profile. GET returns private defaults before first save. |
| POST `/community/teams/create/` | Player | Create a team and its captain's active membership. |
| GET `/community/teams/{id}/` | Public | Team summary, roster, and own role and pending request kind when signed in. Unpublished player details are redacted. |
| PUT `/community/teams/{id}/edit/` | Captain | Replace team settings and recruitment preferences. |
| POST `/community/teams/{id}/apply/` | Player | Empty object. Public profile and open recruitment required. |
| POST `/community/teams/{id}/invite/` | Captain | `player_id` of a published active Player. |
| GET `/community/requests/` | Player | Paginated incoming/outgoing invitation and application history. |
| POST `/community/requests/{id}/decision/` | Parties | `action` is `accept` or `reject` for recipient and `withdraw` for sender. |
| POST `/community/teams/{id}/leave/` | Member | Empty object. 204 on success or repeat leave. |
| GET `/community/memberships/` | Player | Paginated own membership history with `joined_at` and `left_at`. |
| GET `/community/teams/{id}/recommendations/` | Captain | Paginated ranked candidates with `player`, `score`, `breakdown`, `weights` and category-level `reasons`. Supports directory filters. |

Profile input uses `display_name`, `city` (slug or null), `sports` (slugs), `about`, `avatar` (empty, `mint`, `sky`, `violet`), `is_public` and `show_details`. Teams use `name`, `description`, `city`, `sport` and `recruiting`. Both inputs support `level` (empty, `BEGINNER`, `INTERMEDIATE`, `ADVANCED`), `positions` (`goalkeeper`, `defender`, `midfielder`, `forward`, `flexible`), and `availability` (distinct options such as `5-evening`, where Monday is 0 and each day has `morning`, `afternoon`, `evening`). Profile creation starts private. A repeat identical pending request returns the existing request. Relevant 409 codes are `REQUEST_PENDING`, `ALREADY_MEMBER`, `RECRUITMENT_CLOSED`, `PUBLIC_PROFILE_REQUIRED`, `INVALID_TRANSITION`, `PLAYER_UNAVAILABLE` and `CAPTAIN_CANNOT_LEAVE`. Captain-only edits return `CAPTAIN_REQUIRED` for another Player.

### Private split payments

| Method and path | Actor | Request / result |
|---|---|---|
| GET `/bookings/{id}/split/` | Private booking organizer | Returns `{group: …}` with null before setup. |
| POST `/bookings/{id}/split/` | Private booking organizer | `mode`, `invitees`, optional `shares`. Returns 201 with split ID. |
| GET `/splits/` | Player | Paginated groups of which the Player is organizer or an invitee. |
| GET `/splits/{id}/` | Organizer or invitee | Booking display summary, visible allocation and amounts by state, caller's events. |
| POST `/splits/shares/{id}/decision/` | Share payer | `action` is `accept` or `decline`. |
| POST `/splits/shares/{id}/simulate/` | Share payer, mock mode | `action` is `start`, `success` or `failure`, with current integer `attempt`. Returns `receipt` and current authorized `group`. |

POST operations require an `Idempotency-Key`. Setup modes are `EQUAL` and `CUSTOM`. `invitees` contains one to twenty-nine distinct published player IDs. The organizer is added by the server. Custom `shares` contains one `{player_id, amount_kzt}` per payer, including the organizer. Equal mode derives all amounts. The server rejects totals, payer identities or settlement state supplied by the client. The amount and payer assigned by the reservation and share are immutable.

Group summaries report `OUTSTANDING`, `PENDING`, `PAID`, `FAILED`, `REFUNDED`, `VOID` totals within the caller's visibility. An invitee gets only their own share and no private booking ID; other payment intent IDs and events are withheld even from the organizer. Simulation closes when a reservation starts or is cancelled. Repeat requests with the same operation and key replay the recorded receipt. Inconsistent key reuse returns `IDEMPOTENCY_CONFLICT`. Other errors include `SPLIT_EXISTS`, `SPLIT_CLOSED`, `INVITATION_REQUIRED`, `PAYMENT_ATTEMPT_CHANGED`, `INVALID_TRANSITION`, and `MOCK_PAYMENTS_DISABLED`. Payment simulation has no card fields or facility settlement.

### Flexible pricing

| Method and path | Actor | Request / result |
|---|---|---|
| GET `/owner/facilities/{id}/pricing/` | Venue owner | Base `hourly_price_kzt` and rules. |
| PATCH `/owner/facilities/{id}/pricing/` | Approved venue owner | Replace base `hourly_price_kzt`. |
| POST `/owner/facilities/{id}/pricing/rules/` | Approved venue owner | Create a rule. |
| PUT `/owner/facilities/{id}/pricing/rules/{rule_id}/` | Approved venue owner | Replace a rule. Enable or disable through the full rule body. |
| GET `/owner/facilities/{id}/pricing/preview/?starts_at={timestamp}` | Venue owner | Effective `hourly_price_kzt`, `source` (`BASE`, `RULE`, `SLOT_OVERRIDE`), optional `rule`, Almaty time, and slot duration and total if an exact published kickoff exists. |

Rule inputs are `label`, `weekday` (0–6, Monday first), `start_minute` (0–1439), `end_minute` (1–1440, exclusive), `effective_from` and `effective_through` (nullable ISO dates, inclusive), `hourly_price_kzt` (positive integer), `priority` (0–100) and `enabled`. Conflicting enabled rules at the same priority return 409 `RATE_OVERLAP`. Cross-owner access returns 404. Existing booking POST shape is preserved. The browser sends `expected_total_price_kzt` and offers explicit reconfirmation after 409 `PRICE_CHANGED`. Open match publication and payment contracts are unchanged.

## Sprint 6 — Operations, community trust and catalog expansion

| Method and endpoint | Access and contract |
|---|---|
| GET `/owner/analytics/`, `/owner/analytics/export/` | Approved owner. Optional `start`, `end`, `facility`. Inclusive Almaty dates, up to 92 days. Returns aggregated JSON or authorized CSV. |
| GET `/admin/analytics/`, `/admin/analytics/export/` | Staff Admin. Same filters with platform-wide access. |
| GET `/facilities/{id}/reviews/` | Public listing, optional `sort=newest\|highest\|lowest`, pagination, visible reviews, summary and rating distribution. |
| GET `/reviews/?facility={id}` | Player's own eligible bookings and review summaries at the venue. Paginated. |
| POST `/reviews/` | Player. `booking_id`, integer `rating` 1–5, optional `text` up to 1,000 characters. 201 or 409 `REVIEW_EXISTS`. |
| PATCH, DELETE `/reviews/{id}/` | Author. PATCH replaces rating and text. DELETE marks removed. Removed reviews are terminal. |
| PUT `/reviews/{id}/reply/` | Approved owner of the venue. Visible review, `text` up to 1,000 characters. |
| POST `/reviews/{id}/report/`, `/facilities/{id}/report/` | Authenticated user. `reason` 8–500 characters. Returns open complaint, with repeated open complaint returning the existing record. |
| GET `/notifications/`, `/notifications/unread/` | Authenticated inbox and private unread count. Inbox accepts `unread=1` and pagination. |
| PATCH `/notifications/{id}/`, POST `/notifications/read-all/` | Authenticated recipient only. PATCH takes `read` boolean. Bulk operation takes an empty object. |
| GET, PUT `/notifications/preferences/` | Read available event kinds and replace own `disabled_kinds` list. |
| GET `/admin/overview/`, `/admin/users/` | Staff Admin. Real platform counts and paginated user directory. User directory filters by `q`, `role` and `state=active\|suspended`. |
| GET `/admin/records/{resource}/` | Staff Admin. Resources are owners, facilities, bookings, reviews, reports, match-payments, split-payments and audit. Supports pagination and applicable `q` and `state` filters. Reviews may also filter `target` by UUID. Split payment inspection caps each recent ledger preview at 20 events. |
| POST `/admin/users/{id}/state/` | Staff Admin. `active`, `confirmed: true` and `reason`. Admin targets return 403. |
| POST `/admin/reviews/{id}/decision/` | Staff Admin. `state=VISIBLE\|HIDDEN\|REMOVED`, `confirmed: true` and `reason`. |
| POST `/admin/reports/{id}/decision/` | Staff Admin. `state=RESOLVED\|DISMISSED`, `confirmed: true` and `reason`. |

Analytics sends no user identities and uses null rates for zero denominators. Mock totals are grouped by ledger event date. Active status changes revoke sessions without deleting historical records. Existing owner/facility approval, private booking and match API contracts remain in use. All unsafe HTTP requests use session CSRF.

### Final release safeguards

Public facility review rows return a nullable `author` display name. A null value means the reviewer has no public player profile. Clients should display a translated anonymous-review label. A supplied public name remains source-language content.

Authenticated complaint submissions are limited to 12 new cases per account per 15-minute window across both facility and review targets. An existing open case still returns `200` on retry. Requests over the limit return `429 RATE_LIMITED` with `Retry-After`. The proxy can reject request payloads above 32 KiB with HTTP 413 before parsing. The production proxy also imposes an IP request budget.

In production, mock settlement requires both isolated demo flags. A recognized split simulation receipt still returns `403 MOCK_PAYMENTS_DISABLED` after settlement is disabled. Mock histories and non-settlement transitions continue respecting their original permissions.
