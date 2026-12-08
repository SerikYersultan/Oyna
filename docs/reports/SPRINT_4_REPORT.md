# Oyna 2.0 | Sprint 4 and Release 1 report

**US-10, US-11 and US-12 · 15 planned story points · Local verification on 1 December 2026**

## 1. Implemented user stories

| Story | Delivered |
| --- | --- |
| US-10 · 5 SP | An approved venue owner publishes a match for an approved football facility on a free, published 60-minute slot. The server snapshots ten equal KZT shares and atomically creates an exclusive hold. The owner workspace, discovery and facility pages show real matches and counts. |
| US-11 · 5 SP | Players discover, join and leave matches. Each active join has one place and one mock intent. A pending or paid place counts toward the cap of ten. Released players can rejoin while registration is open. Personal history shows participation, payment and match status. |
| US-12 · 5 SP | Mock payments, ledger events, retries, atomic settlement, group booking history and automatic expiration are implemented. No real money will be charged. |

Discovery supports Almaty date and city filtering, plus venue-specific links. The detail page shows a 5 vs 5 visualization from aggregate paid and held counts, an Almaty cutoff countdown, and personal participation controls. The owner dashboard displays real open-match counts and an owner-scoped publication and management view.

## 2. Match and payment lifecycle

| Transition | Result |
| --- | --- |
| Owner publishes | Creates `OPEN` and an active `MATCH_HOLD` at the same instant in the database, including with zero participants. A private booking, owner block or another active match claim precludes publication. |
| Player joins | Creates a `PENDING_PAYMENT` participation and a `PENDING` mock intent. The existing active join is returned for a duplicate request while registration is open. |
| Simulated failure | Records a `FAILED` ledger event, marks the intent FAILED and releases the place. That payment outcome is terminal. |
| Player leaves before cutoff | Sets participation to `RELEASED` and refunds a successful mock payment once. A pending intent may still report a late success, which is immediately refunded. |
| Tenth active success before cutoff | Checks the existing hold, creates one group booking, converts `MATCH_HOLD` to `MATCH_BOOKING` without releasing it, and sets the match to `CONFIRMED`. The ten paid players can see the group booking. |
| Cutoff reached without settlement | Sets the match to `EXPIRED`, releases its hold and active places, marks pending intents FAILED with reason EXPIRED, and refunds successful payments once. |
| Late success after release or expiry | Records success and one refund for an eligible pending or expiry-failed intent. It leaves the participation released and preserves terminal match state. |

A confirmed group booking has no individual cancellation. A mismatched hold is flagged for review, skips settlement and goes through expiry and refunds. Event-key replays create no additional ledger entries. Request-key replays return the stored result and conflicting key reuse is rejected.

## 3. Database migrations and API endpoints

- `matches.0001_initial` creates OpenMatch, Participation, MockPayment and PaymentEvent. It adds bounded seat numbers, unique active seats and players, one mock intent per participation, globally unique event keys, unique per-intent event types and a cutoff queue index.
- `bookings.0002_booking_match_alter_booking_player_and_more` adds the group link. Each booking has either a private Player or a confirmed match. Existing private reservations retain their Player references and snapshots.
- The existing PostgreSQL range exclusion and active-slot claim uniqueness constraints remain the final collision safeguard.

| Method and route under `/api/v1` | Purpose |
| --- | --- |
| `GET /matches/`, `GET /matches/<id>/` | Public open discovery and scoped details for closed matches. Lists accept `city`, `date` and `facility_id`. |
| `GET/POST /owner/matches/` | Approved owner’s paginated history and publication on their own facility. |
| `POST /matches/<id>/join/`, `POST /matches/<id>/leave/` | Player participation and release, with CSRF and idempotency. |
| `GET /me/participations/` | Player-owned participation history with optional match and status filters. |
| `GET /payments/<id>/`, `POST /payments/<id>/simulate/` | Payer-only reads and mock simulation. The server supplies the amount and payer identity. |
| `GET /bookings/`, `GET /bookings/<id>/`, `GET /owner/bookings/` | Existing booking views also surface group records for authorized participants and venue owners. |

The [API contract](../api/API_CONTRACT.md) and [architecture](../architecture/ARCHITECTURE.md) document the added response fields and lifecycle decisions.

## 4. Transaction strategy and locking order

Player mutations lock the Player actor for request-key serialization, then the Owner and Facility rows used by scheduling, then the Match and claim. Owner publication and worker expiration start at the Owner and Facility. Payment, withdrawal, settlement and expiry contend on the same match lock. The worker never acquires a Player actor lock.

Database constraints enforce one active seat per player, seat numbers 1–10, one active player per seat, and non-overlapping active claims. Capacity derives from participation records. Successful payment, event insertion, participation change and potential group booking are atomic. Refunds use a system-owned key namespace and a unique event type per intent. A payment event key can never be reused for another intent or another outcome.

## 5. Actual acceptance and regression results

| Check | Observed outcome |
| --- | --- |
| A29–A31 · US-10 | PASS. Zero-player hold, rejection of private, block and match conflicts, strict cutoff, hourly slot and price validation. |
| A32–A37 · US-11 | PASS. Counts include both active states. Duplicate joins use one intent, the last place is exclusive, closed joins are rejected, failed payments release places and withdrawals refund once. |
| A38–A43 · US-12 | PASS. Nine paid leaves OPEN, ten settles once using the same claim, all ten can retrieve the group booking, eight paid expire and refund, late success is refunded without reopening, repeated events and settlement produce no extra effects. Invalid holds flag review and refund on expiry. |
| PostgreSQL suite | 73 tests passed in 11.606 seconds, including all 50 previous backend tests. CSRF, role checks, foreign payment denial, client-side amount tampering and the mock flag were exercised. |
| Chromium suite | All 21 tests passed in 52.5 seconds, including the previous 18 tests and the three Sprint 4 browser flows. |
| Frontend and database checks | Ruff lint and format verification, ESLint, TypeScript, Vite production build, Django system checks, migration drift and Compose builds passed. |

The Sprint 3 browser count assertion now compares the owner dashboard against the scoped API total, which includes group bookings. The first Sprint 4 browser run exposed that outdated fixture assumption and a test harness issue with axe’s browser context. The final regression run used an isolated QA database and an explicit secondary browser context. The in-place upgrade on port 8080 preserved 3 accounts, 20 facilities, 360 slots and the original manual block before adding the demo fixtures. The localhost smoke test passed for public discovery, match detail, login, owner management and Player participation history. All four Compose services were healthy.

## 6. Concurrency evidence

The test threads asserted distinct PostgreSQL backend process IDs and synchronized their independent requests. Invariants were checked after each race.

| Race | Expected and observed result |
| --- | --- |
| Private reservation vs publication | One 201 and one 409. Exactly one active claim and one winning record. |
| Conflicting publications by the same owner | One 201 and one 409 with a single match and hold. |
| Two distinct owner accounts targeting one slot | The venue owner gets 201. The foreign owner receives 404. Exactly one hold. |
| Two players competing for the tenth place | One 201 and one 409 CAPACITY_FULL. Ten active places and ten intents. |
| Parallel join by the same player | A 201 and a 200 reference one participation and one intent. |
| Parallel payment retries | Both return 200. One payment event is persisted. |
| Final success vs expiry | One terminal result under the match lock. The observed expiry winner released the hold and refunded the late tenth payment along with the prior nine. |
| Withdrawal vs success | Both return 200, with a released participation and one refund. |
| Repeated settlement | Both requests retrieve the same confirmed group booking. |
| Same event key across intents | A 200 and a 409, with one ledger event. |

The ten Sprint 3 same-slot races passed again. [PostgreSQL transcript](../sprint-4/postgresql-concurrency.txt)

## 7. Expiration scheduler verification

The Compose `match-worker` runs `expire_matches --watch` every five seconds and writes a heartbeat after a successful pass. Its health check requires a heartbeat less than 25 seconds old. The one-shot command is also available as `docker compose exec -T backend python manage.py expire_matches`.

A real short-cutoff QA fixture started OPEN with one paid place. After 21 seconds the worker had expired it, released the claim, removed all active places and written exactly one refund event. All domain reads during that observation were read-only. The worker reported healthy. [Worker verification output](../sprint-4/scheduler.txt)

## 8. Screenshots

| Interface | Captures |
| --- | --- |
| Open discovery | [Desktop](../sprint-4/discovery-1440.png) · [Mobile](../sprint-4/discovery-390.png) |
| Match detail | [390 px](../sprint-4/match-390.png) · [768 px](../sprint-4/match-768.png) · [1024 px](../sprint-4/match-1024.png) · [1440 px](../sprint-4/match-1440.png) · [Dark](../sprint-4/match-dark.png) |
| Match states and history | [One paid place](../sprint-4/match-one-paid.png) · [Confirmed](../sprint-4/confirmed-match.png) · [Expired](../sprint-4/expired-match.png) · [Participation history](../sprint-4/participation-history.png) · [Group booking](../sprint-4/group-booking.png) |
| Mock checkout | [Light](../sprint-4/mock-checkout.png) · [Dark](../sprint-4/mock-checkout-dark.png) · [Withdrawal dialog](../sprint-4/leave-dialog.png) |
| Oyna Business | [Publication](../sprint-4/owner-publication.png) · [Desktop management](../sprint-4/owner-matches.png) · [Mobile management](../sprint-4/owner-matches-390.png) |

Chromium checks covered page-level overflow at 390, 768, 1024 and 1440 px. The exercised WCAG 2.1 AA axe scans reported zero violations. Screenshots are saved exclusively in `docs/sprint-4/`.

## 9. Changed files and known limitations

| Area | Files |
| --- | --- |
| Match domain, ledger and expiry | `backend/apps/matches/`, `backend/config/settings.py`, `backend/config/urls.py` |
| Group bookings | `backend/apps/bookings/{models,representation,views}.py`, `backend/apps/bookings/migrations/0002_booking_match_alter_booking_player_and_more.py` |
| Runtime | `compose.yaml`, `.env.example` |
| Frontend | `frontend/src/features/matches/`, `frontend/src/features/{accounts,bookings,business,facilities}/`, `frontend/src/app/App.tsx`, `frontend/src/shared/useResource.ts`, `frontend/src/styles.css` |
| Checks and documentation | `frontend/tests/sprint-4.spec.ts`, `frontend/tests/sprint-3.spec.ts`, `docs/sprint-4/`, `README.md`, `ARCHITECTURE.md`, `API_CONTRACT.md`, `SPRINT_4_REPORT.md` |

The 5 vs 5 diagram visualizes aggregate place status. Team assignment, player matching and other R2 features remain roadmap items. Cross-browser and manual assistive-technology testing remain outstanding. Operational review of corrupted holds uses the owner review flag and backend logs. The mock ledger is local only.

## 10. Startup and synthetic demo accounts

From the repository root:

```bash
python scripts/init-local-env.py
docker compose up --build -d --wait
docker compose ps
curl -fsS http://localhost:8080/api/v1/health/
```

Set `OYNA_MOCK_PAYMENTS=1` in an existing local `.env` if it lacks the flag. The generated local template already opts in. Without the flag, simulation is disabled.

| Account | Email |
| --- | --- |
| Player | `player@demo.example.test` |
| Approved owner | `owner@demo.example.test` |
| Admin | `admin@demo.example.test` |
| Ten match players | `match-player-01@demo.example.test` through `match-player-10@demo.example.test` |

Retrieve their shared local development password with `sed -n 's/^OYNA_DEMO_PASSWORD=//p' .env`. No credentials are included in screenshots or logs.

## 11. Reproduce confirmation and expiry

```bash
docker compose exec -T backend python manage.py demo_matches
docker compose exec -T backend python manage.py demo_matches --run
docker compose exec -T backend python manage.py demo_matches --short-cutoff
docker compose logs --tail=10 match-worker
```

The first command creates labeled open fixtures and deterministic synthetic account identities. The second runs ten joins and successes for one match and eight for another, then advances the incomplete fixture to its cutoff using the real expiration service. It prints the group booking and the eight refunds. Each seeded match player can open My Bookings. Players 01–08 also see the expired participation and refund in My Matches. The short-cutoff option creates a paid incomplete match for real-time worker verification. The fixtures preserve previous records. [Executed demonstration output](../sprint-4/demo.txt)

To reproduce full regression in the temporary QA database:

```bash
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml up --build -d --wait
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml exec -T backend python manage.py demo_matches --run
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
  OYNA_DEMO_PASSWORD="$(sed -n 's/^OYNA_DEMO_PASSWORD=//p' ../.env)" OYNA_SPRINT_4_SCREENSHOTS=1 npm test
)
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml stop
```

## 12. Release 1 readiness and Sprint 5 prerequisites

Release 1 is implemented and locally reproducible. Team sign-off, the charter’s real player and owner usability sessions, operator feedback and Jira work remain pending. Automated coverage is engineering evidence. The next sprint needs team acceptance, prioritized Release 2 stories, and agreed scope, estimates and payment boundaries before implementation.
