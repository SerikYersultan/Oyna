# Oyna 2.0 — System Architecture & Data Model

## 1. Baseline and scope

Source: revised TSIS 5 pp. 1–3; revised TSIS 6–7 pp. 1–6 and 9–12. All planned SP and capacity are preliminary. R1 is an Almaty football pilot on a multi-sport-capable data model. Use 20 explicitly labeled sample venues, not claimed real partners. A role-aware responsive web application serves players, owners and admins.

| Sprint | Stories | SP | Deliverable |
|---|---|---:|---|
| 1 | US-01, US-02 | 8 | Accounts, roles, catalog API/UI, Docker vertical slice |
| 2 | US-04, US-03, US-09, US-05 | 14 | Details, filters, owner scheduling, approval, availability |
| 3 | US-06, US-07, US-08 | 11 | Private booking, cancellation, exclusive conflicts, history |
| 4 | US-10, US-11, US-12 | 15 | Open matches, capacity, mock settlement, expiry, QA |
| Total | US-01–12 | 48 | R1 acceptance gate |

US-01–08 are original Must stories (28 SP); US-09–12 are proposed Must extensions (20 SP). Keep all. R2 (S5–S6): team/player matching, refined split payments, flexible pricing, analytics, reviews, notifications, additional sports/cities. Real acquiring, payouts, native apps, advanced AI and nationwide commercial rollout are outside current charter. Basic admin verification is R1; enhanced admin moderation is R2.

## 2. Architecture

Use a modular monolith rather than microservices. React + TypeScript (Vite proposed), Django REST Framework + Django ORM, PostgreSQL, Docker Compose, GitHub and Jira match the revised Charter. Proposed same-origin delivery: reverse proxy serves frontend assets and forwards `/api/v1/` to Django; development Vite proxy uses the same path. PostgreSQL is not directly exposed publicly. Use Django sessions with secure HTTP-only cookie and CSRF on unsafe methods. No production card data or real payment provider. Versions should be pinned after checking compatibility in the repository; no versions are asserted here.

```mermaid
flowchart TD
  P[Player] --> UI[React TypeScript web UI]
  O[Verified owner] --> UI
  A[Admin] --> UI
  UI -->|same-origin HTTPS JSON and session| API[Django REST API]
  API --> AU[Accounts and approvals]
  API --> FA[Facilities and availability]
  API --> BK[Bookings and exclusive claims]
  API --> MA[Matches and participation]
  API --> PY[Open match mock payments and settlement]
  API --> CO[Community]
  API --> SP[Private booking splits]
  API --> PR[Venue pricing]
  SP --> BK
  BK --> PR
  CO --> DB
  SP --> DB
  PR --> DB
  AU --> DB[(PostgreSQL)]
  FA --> DB
  BK --> DB
  MA --> DB
  PY --> DB
  JOB[Scheduled Django expiry command] --> MA
  JOB --> PY
```

Repository proposal:

```text
oyna/
  backend/
    manage.py
    config/              # settings, urls, WSGI/ASGI
    apps/
      accounts/          # custom User before first migration; roles/approvals
      facilities/        # cities, sports, facility, photos, slots
      bookings/          # claims, bookings, policies, services
      matches/           # publication, joining, state transitions
      community/         # profiles, teams, recruitment and matching
      splits/            # private split allocations and mock ledger
      pricing/           # tariff rules and preview
    tests/               # domain, API, PostgreSQL concurrency
  frontend/
    src/
      app/               # route guards, layout, session bootstrap
      features/          # auth, facilities, owner, bookings, matches, admin
      shared/            # UI, api client, dates, errors
    tests/
  docs/                  # TSIS, architecture, API, evidence, change log
  compose.yaml
  .env.example
  .gitignore
  README.md
```

Dependencies: serializers validate input; views authenticate/authorize and call services; services own business logic and transaction boundaries; models/migrations enforce invariants; UI only presents server state. Avoid duplicated booking logic in views, serializer hooks and frontend. Background expiry can run as a scheduled Django management command (proposed one-minute polling) and on relevant writes. No Redis or paid service required for R1.

## 3. Database specification

IDs are UUIDs or consistent integer IDs (choose UUID for public entities); timezone-aware datetimes stored as UTC, displayed in Asia/Almaty. Money: integer KZT (nonnegative), no floating point. Hourly price and total price are distinct; duration-based private quote uses `hourly_price_kzt * duration_minutes / 60` rounded to nearest tenge half-up; server calculates and snapshots the quote. Pilot matches use 60 minutes; total 10,000 KZT is illustrative, actual configured total must be divisible by 10 in R1. Use normal Django password hashing and normalized unique email; never store raw passwords.

```mermaid
erDiagram
  USER ||--o{ FACILITY : owns
  CITY ||--o{ FACILITY : located_in
  FACILITY ||--o{ FACILITY_SPORT : supports
  SPORT ||--o{ FACILITY_SPORT : classifies
  FACILITY ||--o{ FACILITY_PHOTO : contains
  FACILITY ||--o{ SLOT : offers
  FACILITY ||--o{ SLOT_CLAIM : protects
  SLOT ||--o{ SLOT_CLAIM : targets
  SLOT_CLAIM ||--o| BOOKING : backs
  SLOT_CLAIM ||--o| OPEN_MATCH : holds
  USER ||--o{ BOOKING : reserves
  OPEN_MATCH ||--o{ PARTICIPATION : contains
  USER ||--o{ PARTICIPATION : joins
  OPEN_MATCH o|--o| BOOKING : settles_to
  PARTICIPATION o|--o{ MOCK_PAYMENT : pays
  BOOKING o|--o{ MOCK_PAYMENT : pays
  MOCK_PAYMENT ||--o{ PAYMENT_EVENT : records
  USER ||--o{ IDEMPOTENCY_RECORD : requests
```

### Entities and key constraints

| Entity | Essential fields and constraints |
|---|---|
| User | id, email normalized unique, password hash, role PLAYER/OWNER/ADMIN, is_active, display_name, city nullable, owner_status PENDING/APPROVED/REJECTED (owner only). ADMIN created through trusted CLI/admin procedure, never self-registration. |
| City / Sport | id, unique slug, display_name; seeded Almaty and football; additional records support R2. |
| Facility | id, owner_id FK, city_id FK, name, address, description, optional lat/lng, hourly_price_kzt > 0, is_active, verification_status, is_sample, timestamps. Only active approved venues with approved active owners visible publicly. |
| FacilitySport | facility_id, sport_id, unique pair. At least one sport before publication. |
| FacilityPhoto | facility_id, safe local/media URL, alt text, display_order; no private uploads in public responses. |
| Slot | id, facility_id, starts_at, ends_at, price snapshot/override optional, is_published, created_at. ends > starts, unique facility+start+end. May offer alternative overlapping durations; availability uses claims, not slot labels. |
| SlotClaim | id, facility_id, slot_id (nullable only for manual interval blocks), start/end, kind PRIVATE/OWNER_BLOCK/MATCH_HOLD/MATCH_BOOKING, released_at nullable. Active = released_at IS NULL. Validate facility and interval consistent with slot. PostgreSQL exclusion constraint prevents overlapping active claims for same facility. |
| Booking | id, claim_id unique, player_id nullable for group match, match_id nullable unique, status CONFIRMED/CANCELLED, total_price_kzt, created_at, cancelled_at. Exactly one of private player or group match; linked group players see booking through participation. |
| OpenMatch | id, claim_id unique, owner_id, status OPEN/CONFIRMED/EXPIRED, cutoff_at, capacity=10, min_players=10, total_price_kzt, price_per_player_kzt, created_at. Cutoff strictly before start and after publication; match capacity fixed. |
| Participation | id, match_id, player_id, status PENDING_PAYMENT/PAID/RELEASED, joined_at, released_at; partial unique active (match_id, player_id) for PENDING_PAYMENT/PAID. Keep released records for audit. |
| MockPayment | id, booking_id XOR participation_id, amount_kzt, status PENDING/SUCCESS/FAILED/REFUNDED, provider='MOCK', created_at, settled_at. One intent per participation; optional private mock payment is not required for R1. |
| PaymentEvent | id, payment_id, event_key unique, event_type SUCCESS/FAILED/REFUND, created_at, amount_kzt. Reject key reuse with inconsistent payload. Ledger records simulated events only. |
| IdempotencyRecord | actor_id, operation, key, request_hash, response_status, response_body, created_at; unique actor+operation+key. Successful operation stored atomically; reuse same key with different data -> 409. No secrets in stored response. |

Use foreign keys and conservative deletion (PROTECT for financial and booking records; deactivate instead of delete). Add indexes on catalog visibility/city/price, sport relations, slot facility/start, booking player/status, match status/cutoff, participation match/status. Implement migrations including PostgreSQL `btree_gist` extension. Django exclusion constraint conceptual form: `EXCLUDE USING gist (facility_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&) WHERE (released_at IS NULL)`; actual SQL/migration syntax must be tested. Adjacent ranges allowed. Do not rely on a unique start time or client-side availability alone.

## 4. Domain transitions and concurrency

### Rules shared by all reservation paths (US-05/06/07/09/10)
- Server time is authoritative. Future availability requires published slot, active approved venue/owner, `starts_at > now`, no overlapping active claim. Read-only catalog cannot guarantee final availability; re-check inside transaction.
- Lock facility row first (`select_for_update` in `transaction.atomic`); then relevant match/booking/claim/participation in a consistent order. All writes affecting a facility use this protocol; DB exclusion is final safety net. Catch exclusion violations outside the inner transaction/savepoint and return 409.
- Manual owner blocks use the same claim system. Owner cannot overwrite or release a customer's booking or match hold. Slot edits/deactivation that affect active claims rejected. Venue deactivation with existing future bookings must be handled explicitly; proposed R1 reject until resolved. Existing records stay visible to authorized participants even if hidden from catalog.
- Idempotency keys required for create/cancel/join/payment and settlement operations as listed in API. Same successful request returns original response; no double effects. Conflicting key reuse rejected. Retries of failed requests may re-evaluate availability.

### Private booking
`AVAILABLE -> active PRIVATE claim + CONFIRMED booking`. Cancel only by booking player at least 2 hours before starts_at (exactly 2h allowed). `CONFIRMED -> CANCELLED`, set released_at; any successful mock payment refunded exactly once. Repeated cancellation returns existing cancelled state. No real money. Reject past or already started slot; no partial overlaps allowed. Group match cancellation after confirmation is outside R1 unless sponsor approves a policy.

### Open match publication and settlement

```mermaid
stateDiagram-v2
  [*] --> OPEN: exclusive claim created
  OPEN --> CONFIRMED: 10 PAID before cutoff / reuse claim
  OPEN --> EXPIRED: cutoff reached and not confirmed
  CONFIRMED --> [*]
  EXPIRED --> [*]
```

1. Owner publishes available slot with cutoff in the future and before start; capacity/minimum 10; create MATCH_HOLD claim and OPEN match in same transaction. Private reservation is blocked even while match has 0 players.
2. Join (PLAYER only): lock facility and match, check OPEN and `now < cutoff`, count active PENDING_PAYMENT + PAID, reject if 10. Create one PENDING_PAYMENT participation and one MOCK intent. Duplicate active join returns same participation. Released player may rejoin with a new record while OPEN and before cutoff.
3. Successful mock event changes participation to PAID; failed event releases place. Withdrawal before cutoff while OPEN releases participation, refunds prior SUCCESS once; if pending payment becomes successful after release/expiry, record a refund once without reinstating participation. Late mock events must not change terminal match state. Invalid or conflicting event transitions rejected. Mock success is initiated by participant through test endpoint, not a real provider callback.
4. Settlement is evaluated in same transaction as last successful payment; only 10 paid active participants, valid exclusive hold and `now < cutoff` can confirm. Create exactly one group booking, convert the SAME active claim from MATCH_HOLD to MATCH_BOOKING (no release gap), set match CONFIRMED. Retry returns existing booking. No duplicate booking or payment ledger entries. All ten participants see their group booking in My Bookings.
5. At `now >= cutoff`, OPEN match expires: release claim, set EXPIRED, release active participations; refund successful mock payments once. Pending intents can be marked FAILED with reason EXPIRED. Repeat expiry is a no-op. If hold invariant fails, flag conflict for QA/admin review; do not create booking, refund on expiry. Jobs must be transaction-safe and repeatable.
6. Do not permit the client to set status, price, user identity, count or payment amount. Derived counts come from DB, not a separately writable counter. No real payments/partial payouts.

## 5. Access control

| Capability | Anonymous | Player | Owner approved | Admin |
|---|---|---|---|---|
| Catalog/details/availability/open match list | yes | yes | yes | yes |
| Register PLAYER or OWNER (pending) | yes | — | — | — |
| Private booking, join, payment, own history | no | own only | no | no |
| Manage own facilities/slots/blocks/open matches | no | no | own only | no |
| Approve owner and venue, view moderation state | no | no | no | yes |

Pending owners may access their own draft facility and approval status but cannot publish. Check role and object ownership on every write and private read, including direct URL access. Use 404 for private resources belonging to another actor; 403 for role/approval denial. Restrict admin routes. CSRF, input validation, login throttling, CORS restricted, HTTPS and environment-based secrets; no public logs containing credentials, mock keys or unnecessary PII. No hardcoded production secrets; demo credentials local only.

## 6. UI navigation and behavior (preliminary, for next design phase)
Player: Home → Catalog (city/sport/price filters) → Venue details → calendar → confirm private booking → My Bookings; Open Matches → details/capacity → Join → test payment → status/history. Owner: verification status → facility list/details → calendar/manual block → publish open match → participant count/status. Admin: approval queue → owner approval → venue verification. Use responsive layouts, loading/empty/error/unauthorized states, accessible labels and clear statuses; currency KZT, times Almaty. Sprint 5 adds Community, private booking splits and Business Pricing. Map/distance, ratings, notifications and analytics remain Release 2 roadmap items. Use sample-data labels and mock-payment banner.

## 7. Quality and operations
Docker services db, backend, frontend/proxy; optional expiry command runner. Health checks, persistent DB volume, migration on explicit deploy/startup step; never destroy volume automatically. Use reproducible `.env.example`, deterministic seed, documented backup/restore. CI runs formatter/linter, backend tests against PostgreSQL, frontend tests and build, end-to-end smoke. DoD: reviewed PR, migrations, integrated UI/API, GWT evidence, Jira linkage, review demo. Tests/CI status not claimed until executed. Academic cash cap $0; use local fallback if free hosting is unsuitable. No paid services without approval.

### Sprint 2 implementation decisions

- Offered slots for the same facility cannot overlap, including withdrawn rows. Adjacent slots are valid. This narrows the blueprint's alternative-duration option to meet the Sprint 2 overlap requirement. Later changes to that rule require a migration and acceptance coverage.
- PostgreSQL enforces separate exclusive ranges for offered slots and for active claims using `btree_gist` and end-exclusive upper bounds. A claim can cover part of a slot, and any overlap makes that slot unavailable. Reserved and held states are read projections of claim kinds. Sprint 2 writes only manual owner blocks.
- Scheduling and verification writes that share an owner acquire the owner row lock before the facility row lock. After that, code locks or changes the slot and claim records for the facility. Sprint 3 must participate in the same locking order wherever it also needs the owner lock, and recheck current availability before claiming a slot.
- Working hours use a single daily Asia/Almaty interval with same-day start and end. Sample locations preserve fictional addresses and original illustrations. Verified listings may include a supplied coordinate pair with an on-demand map link.

### Sprint 3 implementation decisions

- The booking model links each private reservation to one protected claim and one Player. Claim timestamps carry the agreed interval. Integer KZT and the venue display summary are snapshots on the booking. The stored lifecycle has CONFIRMED and CANCELLED states. Completion is derived from a confirmed claim’s end time.
- Booking and cancellation first lock their Player actor for idempotency, then the venue owner and facility in the same order used by owner scheduling and approval. They then read or lock the relevant slot, booking and claim. Role rules keep Player actor rows distinct from venue Owner rows. The facility lock is acquired before slot or claim mutation.
- The range exclusion constraint covers all active claims, including manual blocks. A partial unique constraint also rejects a second active claim attached to the same slot. Reserve inserts the claim, booking and idempotency record within one transaction. Cancellation marks the claim released and the booking cancelled within one transaction. Both paths preserve released claims for history.
- Sprint 3 performs no payment settlement. The shared claim model keeps match hold and match reservation kinds available for Sprint 4. Sprint 4 will need a booking ownership model that supports match participants as well as the existing private Player rows.

### Sprint 4 implementation decisions

- Match publication claims an existing 60-minute football slot under the same venue locks as private booking and manual blocks. PostgreSQL retains the existing exclusion and active-slot uniqueness constraints. Capacity and minimum participation are both ten. Bounded seat numbers and conditional unique active seat/player indexes cap capacity independently of the API.
- Player mutations acquire the Player actor row, then the venue Owner and Facility, then the Match and its claim. Owner publication and expiration begin with the Owner and Facility. The scheduler does not lock Player actors. All match writes use the match lock before changing participation or payment rows.
- Each participation has one protected mock intent. Client event keys are unique across intents, and each intent can record at most one event of a given type. The internal refund key has a reserved namespace. Confirmation and refund state changes are part of the same transaction as their ledger events.
- Tenth payment settlement creates the group booking and changes the existing claim kind without releasing it. The booking constraint requires exactly one private Player or one confirmed match. Only paid participants in a confirmed match can see that group reservation. Invalid holds raise a review flag and leave settlement pending until cutoff or valid recovery.
- The Compose match worker scans every five seconds and updates a health heartbeat after a successful pass. Expiry rechecks the cutoff under the same match lock as payment. At or after cutoff, an incomplete match releases its hold, releases participation, refunds successful payments and marks pending intents failed. Late success records a corresponding refund without changing the match or participation state.

## 8. Release 2 roadmap
- Teams and player matching: preferences, search, request/invite and membership rules.
- Split payment refinements: custom group composition and allocation policies; maintain exact total and mock payment safeguards.
- Flexible tariffs: time/day tariff precedence, quote snapshots; avoid price changes on confirmed bookings.
- Owner analytics: utilization denominator is offered hours; confirmed/completed distinction and net revenue; exclude sample/demo data when presenting actual figures.
- Reviews: completed eligible bookings, uniqueness and moderation; notifications with preferences and retry.
- More sports/cities, maps and distance, enhanced admin controls. Real acquiring/payouts require a separate commercial approval and provider/legal review.

Sprint 5 covers the first three candidates on this list. See the [Sprint 5 report](../reports/SPRINT_5_REPORT.md) for the provisional breakdown. The 320-hour R1 cap and conditional 160-hour R2 capacity remain planning figures.

## 9. Sprint 5 implementation

```mermaid
erDiagram
  USER ||--o| PROFILE : edits
  USER ||--o{ TEAM : captains
  USER ||--o{ MEMBERSHIP : joins
  TEAM ||--o{ MEMBERSHIP : records
  USER ||--o{ MEMBERSHIP_REQUEST : participates
  TEAM ||--o{ MEMBERSHIP_REQUEST : receives
  FACILITY ||--o{ RATE_RULE : prices
  SLOT_CLAIM ||--o| BOOKING : reserves
  BOOKING ||--o| SPLIT_GROUP : allocates
  SPLIT_GROUP ||--|{ SPLIT_SHARE : assigns
  USER ||--o{ SPLIT_SHARE : owes
  SPLIT_SHARE ||--|| SPLIT_PAYMENT : tracks
  SPLIT_PAYMENT ||--o{ SPLIT_EVENT : records
```

### Community and recommendations

A Player can publish a discoverable profile. A public minimal profile offers display name and an initials avatar. A separate switch shares city, bio, sports, level, positions and weekly availability. Discovery filters and scoring use visible information. Role identity and contact details stay in Accounts. Pending requests are visible to the two parties. The public roster anonymizes people who keep their profiles private.

A Team has one captain and an active or historical membership per player. The Team row serializes request creation and accept/reject/withdraw/leave. PostgreSQL partial unique indexes enforce one active membership per team/player, one active captain per team and one pending request per team/player. Membership acceptance creates the active row and closes the request together. Leaving closes a member row. Recruitment can be closed to applications while still allowing captain invitations. Captains stay with their teams during this increment.

Availability uses Monday–Sunday labels with morning (06:00–12:00), afternoon (12:00–18:00) and evening (18:00–24:00) in Asia/Almaty. The compatibility score is a deterministic sum with 100 possible points. City and sport are exact catalog matches worth 30 and 10. Availability and positions earn the floor of the category weight times the fraction of requested choices present, worth up to 25 and 15. A selected level earns 20 for an exact match, 10 for an adjacent level and 0 for a two-step difference. Missing or hidden inputs earn zero. Sort by descending points, then Unicode case-folded display name, then UUID. A captain sees published candidates outside the active roster and may filter them before scoring.

### Private split payments

A split has one organizer-owned private reservation, two to thirty positive shares and one participant-specific mock intent per share. The stored booking total is authoritative. Equal allocation gives remainder tenge to the organizer first and then invitees in ascending UUID order. Custom allocation requires one positive integer share per player and an exact total. A deferred PostgreSQL trigger checks the total and group cardinality at commit. Group mode, booking association, roster and share amounts are fixed once invitations are sent. The organizer can see allocations and progress. Each other participant sees their own share, intent and event history.

The organizer starts as accepted. Invitees accept or decline. Payment moves from outstanding to pending, then to paid or failed. Failed payment can enter pending on a new numbered attempt. Closed shares and attempts reject incompatible transitions. Each attempt has at most one outcome and each intent has at most one success and refund. Client mutation keys use the existing actor-scoped receipt store. A replay returns the stored action receipt and the current authorized split summary.

Split writes acquire the Player actor row with PostgreSQL `FOR NO KEY UPDATE`, the venue Owner and Facility, then the Booking and its dependent rows. Actor locking continues to serialize receipts and allows foreign-key checks when another transaction invites a player. Cancellation uses the same venue and booking locks. When allowed by the existing booking cancellation window, it releases the claim, preserves the reservation, refunds paid shares, closes unpaid intents and cancels undecided invitations in one transaction. The scheduler still handles open matches. Private share payment has no effect on the confirmation or claim of the reservation.

### Tariff precedence and quotes

Rules use one Almaty weekday, a half-open time window and inclusive optional dates. Adjacent time windows are allowed. PostgreSQL rejects overlapping enabled same-priority rules on the same weekday and venue when their date ranges also intersect. Disabled rules can be stored for future use. An explicit published slot override has first priority, then the highest enabled matching priority, then the facility base rate. A single rate at kickoff applies to the duration. The existing nearest-tenge half-up rounding applies once. Catalog price filters use the base hourly rate. The availability calendar and checkout show the effective slot price.

Pricing writes lock Owner then Facility, just as private reservation does after locking the Player. That order lets a reservation commit against the current tariff or reject a stale quote before it has any side effects. Tariff-only edits preserve venue verification. Existing booking totals, published match totals and split shares are snapshots. Owner preview shows the chosen rate and, for an existing published kickoff, its duration and total.

## 10. Sprint 6 operations and community trust

```mermaid
flowchart LR
  API[Django REST] --> R[Verified reviews and reports]
  API --> A[Staff moderation and audits]
  API --> Q[Scoped analytics and CSV]
  API --> I[Private notification inbox]
  B[Booking, payment, team and approval services] --> I
  W[Expiry and reminder worker] --> I
  R --> DB[(PostgreSQL)]
  A --> DB
  Q --> DB
  I --> DB
```

Analytics uses one parameterized SQL statement over authorized venue IDs, reservation snapshots, published slot intervals and separate match/split event streams. A transaction-local JIT setting avoids compilation overhead on the short report. Range timestamps use Asia/Almaty. Match customers group by player and distinct booking ID. The financial measures are booking value, a gross completed-value estimate and separate mock volumes. The [Sprint 6 report](../reports/SPRINT_6_REPORT.md#3-analytics-metric-definitions) defines the denominators and measurement limits.

Review eligibility reuses Player visibility and filters to completed, confirmed and unreleased claims. A review belongs to the booking and author, with a unique constraint and range-checked stars. Review text and owner replies render as text. Staff change moderation state under a row lock and create their audit entry and private notice in the same transaction. Complaints refer to exactly one published facility or review and retain a reason and terminal decision.

The inbox uses transaction-local writes and recipient/event uniqueness. The scheduler handles match expiry every five seconds and reservation reminders every minute. Reminder operations take Booking locks without taking venue locks afterward, and foreign keys are checked against Player rows compatible with the existing no-key update lock. Suspension increments an authentication epoch and deactivates the account without altering its bookings, memberships, payments or receipts. Reactivation retains the epoch.

Availability, private booking and pricing are sport-independent. Venue sport membership gates football-only publication in the existing match service. The app offers direct attributed OpenStreetMap navigation for venue-provided coordinates and always displays a text address. English, Russian and Kazakh presentation lives in the frontend dictionary and locale formatters. Backend identifiers and user-generated text remain in their source form.

## Release hardening

The localhost profile and the HTTPS profile have separate database volumes, settings and ingress configurations. Only Nginx publishes a port. The production edge overwrites forwarded identity and scheme, bounds request sizes and applies secure headers. Production never automatically creates demo records. Its explicit taxonomy command creates only the supported cities and sports. An isolated demo requires both mock flags to activate settlement over HTTPS.

New complaints consume a per-account database budget, while an existing open complaint can be retrieved by retrying the same submission. The worker periodically removes expired rate-limit entries. Review attribution keeps a missing public name distinct from source-language names. Checkout, scheduling, expiry, pricing and payment locks and database exclusion constraints retain their established order.

The owner, admin and several account workspaces load route chunks on demand. The homepage shares one sports lookup with its search and discovery UI. Gallery artwork uses smaller WebP derivatives with existing stored PNG paths supported. [Performance and deployment verification](../reports/FINAL_AUDIT_REPORT.md)
