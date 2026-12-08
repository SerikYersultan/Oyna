# Oyna 2.0 | Sprint 3 report

**US-06, US-07 and US-08 · 11 planned story points · Local verification on 1 December 2026**

## 1. User stories and acceptance

| Story | Delivered | Evidence |
| --- | --- | --- |
| US-06 · 5 SP | Players can select a published slot, sign in, review the venue and price, reserve, and cancel by the deadline. The server computes and stores the agreed price. | A12–A17 passed. Coverage includes successful booking, invalid slots, owner blocks, price changes, cancellation, and the exact deadline. |
| US-07 · 3 SP | PostgreSQL protects exclusive claim intervals. Booking and owner scheduling use shared locks and constraints. Successful requests support idempotent retries. | A18–A22 passed. Ten independent PostgreSQL same-slot trials, overlapping and adjacent ranges, retries, and reuse of released times were verified. |
| US-08 · 3 SP | My Bookings shows Upcoming, Completed and Cancelled tabs, booking details, eligibility and an accessible cancellation dialog. Owners see reservations only at their own venues. | A23–A25 passed. Cross-player and cross-owner access, status filters, history retention and owner count/list rendering were verified. |

The search, scheduling and account workflows from Sprints 1 and 2 remain available. Checkout, history, and the related owner page use the Premium Hybrid design and the existing light and dark themes.

## 2. Architecture and database decisions

- A private `Booking` links one Player and one protected `SlotClaim`. The claim carries the agreed interval. The booking stores the integer KZT total and a display snapshot of the facility name, address, city, sample flag and cover image. Later venue and price edits do not rewrite that snapshot.
- Public availability continues to project claims without exposing reservations, player identities or owner block details. Authorized owners receive the player display name in their private reservations list. The dashboard’s upcoming count uses the same paginated API and venue scope.
- Checkout reads the public venue and date-specific availability endpoints. It sends only the selected slot and the expected price for comparison. The booking service recomputes the total from the hourly rate or slot override and uses the same half-up rounding as the calendar.
- Account sessions and CSRF protection are carried forward. Booking reads are scoped to the actor, and private responses use the existing no-store behavior. The API and architecture changes are documented in the baseline files. [API contract](../api/API_CONTRACT.md) · [Architecture](../architecture/ARCHITECTURE.md)

## 3. Transaction and concurrency strategy

Booking and cancellation acquire the Player actor row for idempotency, then the venue Owner and Facility rows in the same order as the scheduling and verification workflows. Reservation reloads the slot and approval state under those locks, checks current time, working hours, publication, price and overlapping claims, then writes the claim, booking and idempotency record in one transaction.

PostgreSQL enforces end-exclusive ranges through the existing `btree_gist` constraint. A separate partial unique constraint protects active claims attached to the same slot. Adjacent times can both be reserved. Owner blocks compete in the same claim table and follow the same venue locking order. Constraint violations are translated after an inner savepoint, and each failed reservation leaves the outer transaction free to roll back.

Idempotency records are scoped to actor, operation and key. Replaying the same successful request produces the stored response. Reusing that key with a different normalized payload returns `IDEMPOTENCY_CONFLICT`. A lost checkout response can be retried with the same key while that checkout is open. A reload reconstructs current availability, and My Bookings shows any committed reservation.

## 4. Lifecycle and cancellation rules

1. Booking an eligible slot creates a `CONFIRMED` booking and an active `PRIVATE` claim. Owners and competing players see that time as reserved.
2. The server accepts cancellation at exactly two hours before the start, including every earlier time. A later attempt returns `409 CANCELLATION_TOO_LATE`.
3. Valid cancellation releases the claim and marks the booking `CANCELLED` in one transaction. The booking, snapshot and released claim remain available for history. Repeated cancellations return the cancelled record.
4. A confirmed session with an end time at or before the server clock appears under Completed. Upcoming includes in-progress confirmed sessions. The derived display category leaves the stored booking status intact.
5. Times are stored and returned in UTC and displayed in Asia/Almaty. Private booking does not collect online payment.

## 5. Migrations and API endpoints

| Migration | Change |
| --- | --- |
| `facilities.0003_slotclaim_unique_active_claim_per_slot` | Adds a partial unique constraint for active claims linked to a slot. Existing owner blocks and schedules are preserved. |
| `bookings.0001_initial` | Creates booking records with unique protected claims, protected Player references, agreed totals, venue snapshots, cancellation consistency and a player history index. |

| Route under `/api/v1` | Access and behavior |
| --- | --- |
| `POST /bookings/` | Player only. Required idempotency key. Accepts `slot_id` and optional `expected_total_price_kzt`. Returns 201. |
| `GET /bookings/` | Player’s own paginated history. Filters include `status` and `period`. |
| `GET /bookings/<id>/` | Player’s own reservation and current eligibility. Foreign or missing IDs return 404. |
| `POST /bookings/<id>/cancel/` | Player’s own reservation. Required idempotency key. Returns its cancelled record. |
| `GET /owner/bookings/` | Approved Owner’s facilities only. Supports venue, Almaty date, status, period and pagination. |

Slot and claim conflicts return `409 SLOT_CONFLICT`. A stale expected price returns `409 PRICE_CHANGED` with the current total and requires explicit confirmation in checkout. The availability calendar is refreshed after a conflict.

## 6. Actual backend and browser results

| Verification | Observed result |
| --- | --- |
| Django on PostgreSQL | 50/50 passed in 6.935 seconds, including 34 previous backend tests. The suite includes authorization, exact cancellation time, one microsecond past the deadline, price tampering, price snapshots, and forced rollback of creation and cancellation. |
| Chromium | 18/18 passed in 41.2 seconds, including 14 previous tests. Verified the complete search through cancellation flow, one submission for a double click, real conflicting booking and quote changes, and owner visibility. |
| Accessibility and layout | Checked 390, 768, 1024 and 1440 px. No page-level horizontal overflow in the tested layouts. Axe reported zero violations in the exercised WCAG 2.1 AA scans. The cancellation dialog supported Escape, focus return and a confirmed cancellation. |
| Build and migrations | Ruff lint and formatting, ESLint, TypeScript, Vite build, both image builds, Django system checks and migration drift checks passed. |

The deadline tests initially moved Django’s session clock along with the booking clock, which expired test sessions before reaching the assertions. The final suite isolates the booking clock from session expiry. The browser suite used a separate QA database for all test reservations. The in-place localhost upgrade preserved 3 accounts, 20 facilities, 360 slots and the existing manual block. All three services were healthy. The live smoke test verified the checkout and history URLs, public availability, guest denial, and authenticated Player and Owner history reads.

## 7. PostgreSQL concurrency evidence

| Scenario | Observed verification |
| --- | --- |
| A18 · same slot, ten trials | Every trial used two independent connections with distinct PostgreSQL backend process IDs and synchronized request starts. All ten returned one HTTP 201 and one HTTP 409 `SLOT_CONFLICT`. Each trial persisted one confirmed booking and one active claim. |
| Player booking versus Owner block | Independent PostgreSQL connections competed for the same interval. One request returned 201 and one 409. The only active claim matched the winning operation, with no orphan booking. |
| Same Player and idempotency key | Two independent requests returned the same 201 body and persisted one booking and one claim. |
| Range and rollback | PostgreSQL rejected a direct overlapping claim, allowed adjacent bookings, and the injected failure before idempotency persistence rolled back booking creation or cancellation atomically. |

[PostgreSQL test output excerpt](../sprint-3/postgresql-concurrency.txt)

## 8. Rendered screenshots

| Interface | Captures |
| --- | --- |
| Checkout | [390 px](../sprint-3/checkout-390.png) · [768 px](../sprint-3/checkout-768.png) · [1024 px](../sprint-3/checkout-1024.png) · [1440 px](../sprint-3/checkout-1440.png) · [Dark](../sprint-3/checkout-dark.png) |
| My bookings | [390 px](../sprint-3/my-bookings-390.png) · [768 px](../sprint-3/my-bookings-768.png) · [1024 px](../sprint-3/my-bookings-1024.png) · [1440 px](../sprint-3/my-bookings-1440.png) · [Dark](../sprint-3/my-bookings-dark.png) |
| Booking interactions | [Confirmation](../sprint-3/confirmation.png) · [Cancellation dialog](../sprint-3/cancellation-dialog.png) · [Conflict recovery](../sprint-3/checkout-conflict.png) |
| Oyna Business | [Facility reservations](../sprint-3/owner-reservations.png) |

Screenshots were captured against the real Compose app with synthetic fixtures. The Sprint 3 capture flag writes only to `docs/sprint-3/`.

## 9. Changed files and known limitations

| Area | Paths |
| --- | --- |
| Booking model and API | `backend/apps/bookings/`, `backend/config/settings.py`, `backend/config/urls.py`, `backend/config/errors.py` |
| Scheduling and shared idempotency | `backend/apps/facilities/models.py`, `schedule.py`, `scheduling_service.py`, `idempotency.py`, `migrations/0003_slotclaim_unique_active_claim_per_slot.py` within the facilities app |
| Frontend | `frontend/src/features/bookings/`, `frontend/src/features/business/{Business,Owner,Reservations}.tsx`, `frontend/src/features/facilities/FacilityDetail.tsx`, `frontend/src/features/accounts/AccountPages.tsx`, `frontend/src/app/App.tsx`, `frontend/src/shared/almaty.ts`, `frontend/src/styles.css` |
| QA and handoff | `frontend/tests/sprint-3.spec.ts`, `docs/sprint-3/`, `README.md`, `ARCHITECTURE.md`, `API_CONTRACT.md`, `SPRINT_3_REPORT.md` |

Verification used Chromium and automated accessibility scans. Other browser engines, a manual screen-reader pass, Jira and formal team acceptance remain pending. Supported booking records currently have one Player. Group ownership and payment behavior belong to Sprint 4.

## 10. Startup and demonstration

From the repository root:

```bash
python scripts/init-local-env.py
docker compose up --build -d --wait
docker compose ps
curl -fsS http://localhost:8080/api/v1/health/
```

Use the [README booking walkthrough](../../README.md#demonstrate-a-private-booking). Search for Arena 01, choose tomorrow in Almaty and select a free time. Sign in as `player@demo.example.test`, confirm in checkout, and inspect the record under [My bookings](http://localhost:8080/bookings). An independent session with `owner@demo.example.test` can view it in [Oyna Business](http://localhost:8080/owner/bookings). Cancel from the Player session and verify the released slot and Cancelled history. Retrieve the local password with `sed -n 's/^OYNA_DEMO_PASSWORD=//p' .env`.

If demo schedules have aged out, extend them with `docker compose exec -T backend python manage.py seed_schedules`.

Run the QA suite using the separate test stack:

```bash
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml up --build -d --wait
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml exec -T backend python manage.py check
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml exec -T backend python manage.py makemigrations --check --dry-run
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml exec -T backend python -u manage.py test --verbosity 2
(
  cd frontend
  npm ci
  npm run lint
  npm run build
  export PLAYWRIGHT_BROWSERS_PATH=/tmp/oyna-playwright
  npx playwright install chromium
  OYNA_DEMO_PASSWORD="$(sed -n 's/^OYNA_DEMO_PASSWORD=//p' ../.env)" OYNA_SPRINT_3_SCREENSHOTS=1 npm test
)
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml stop
```

Ruff 0.17.6 checks run with `backend/.venv/bin/ruff check backend scripts` and `backend/.venv/bin/ruff format --check backend scripts`.

## 11. Sprint 4 prerequisites

- Design the migration for group bookings and participant-scoped history while preserving private Player ownership and cancellation.
- Use the existing venue lock order and shared claims for match publication and settlement. Upgrade the same active claim from hold to confirmed match booking inside the settlement transaction.
- Implement capacity and cutoff checks, idempotent mock payment events, terminal expiry, and exactly-once settlement or refund. Carry forward the private booking, owner block, and exclusion tests into match-versus-private race coverage.
