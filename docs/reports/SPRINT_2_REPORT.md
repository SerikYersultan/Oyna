# Oyna 2.0 | Sprint 2 report

**US-03, US-04, US-05 and US-09 · 14 planned story points · Local verification on 1 December 2026**

## Delivered

| Story | Completed functionality |
| --- | --- |
| US-03 · 3 SP | PostgreSQL-backed name and address search, city and sport filters, inclusive KZT price bounds, Almaty date and availability filters, stable sorting and pagination. The URL preserves applied filters. Reset, validation, loading, empty and retry states are available. |
| US-04 · 3 SP | Facility details include ordered gallery images, descriptions, location, hourly prices, amenities, sports and daily working hours. Hidden and missing facilities return 404. The gallery uses original Oyna pitch illustrations for the demo. Verified listings with supplied coordinates can open an external map. Fictional addresses have an illustrative location panel. |
| US-05 · 3 SP | Date navigation and slot selection use the Asia/Almaty calendar. Published slots are projected from PostgreSQL as available, past, reserved, blocked or held. Owners can also see withdrawn slots. The API validates explicit time offsets, future starts, working hours and valid intervals. |
| US-09 · 5 SP | Oyna Business shows real facility counts and schedules, with draft creation and editing, slot publication and editing, and manual blocking and release. Admin review queues enforce owner-before-venue approval and require a rejection reason. Backend role and ownership checks protect reads and writes. |

Sprint 1 registration, sign-in, sign-out, session security and public catalog behavior passed regression tests. The Sprint 2 pages use the existing Manrope, forest and lime design with dark mode, responsive controls and keyboard navigation.

## Database migrations and scheduling decisions

| Migration | Change |
| --- | --- |
| `accounts.0003_user_owner_review_reason` | Stores the latest owner verification reason. |
| `facilities.0002_scheduling_and_verification` | Adds amenities, daily working hours and facility review reasons. Creates slots, claims and idempotency records. Enables PostgreSQL `btree_gist` and enforces interval checks, exclusive ranges and unique idempotency keys. |

Slot and active-claim ranges are end-exclusive. Adjacent intervals are allowed. An overlapping offered slot returns 409, including an overlap with a withdrawn slot. A partial manual block makes any overlapping published slot unavailable. Scheduling and verification write paths acquire the owner row lock before the facility row lock. Slot and block writes then use the same facility lock, with database constraints as the final safeguard. A retry using the same block key and equivalent content replays the stored result. Reusing a key for different content returns 409.

All material venue edits trigger reapproval. Active claims guard the affected venue against edits, and existing future published slots must fit any proposed working hours. Owner and venue approval state remains authoritative on the server. Decimal slot totals use the applicable hourly rate times duration and round half up to integer KZT. The [API contract](../api/API_CONTRACT.md) and [architecture](../architecture/ARCHITECTURE.md) document these decisions.

## API endpoints

All paths use the existing `/api/v1` prefix.

| Access | Methods and paths |
| --- | --- |
| Public | `GET /facilities/` with `q`, `city`, `sport`, `min_price_kzt`, `max_price_kzt`, `date`, `available`, `sort`, `page`, `page_size` |
| Public | `GET /facilities/<id>/`, `GET /facilities/<id>/availability/?date=YYYY-MM-DD` |
| Public | `GET /cities/`, `GET /sports/` now include numeric lookup IDs. Nested public venue summaries keep their original shape. |
| Owner | `GET/POST /owner/facilities/`, `GET/PATCH /owner/facilities/<id>/`, `GET /owner/facilities/<id>/schedule/?date=YYYY-MM-DD` |
| Approved owner | `POST /owner/facilities/<id>/slots/`, `PATCH /owner/slots/<id>/`, `POST /owner/facilities/<id>/blocks/`, `DELETE /owner/blocks/<id>/` |
| Admin | `GET /admin/owners/`, `POST /admin/owners/<id>/decision/`, `GET /admin/facilities/`, `POST /admin/facilities/<id>/decision/` |

## Actual test results

| Check | Observed outcome |
| --- | --- |
| A06–A07 · US-03 | PASS. Combined filters ran before pagination. Exact price bounds, invalid filters, date, availability and empty results were checked against PostgreSQL. |
| A08–A09 · US-04 | PASS. Stored detail fields and ordered local images were returned. Hidden or missing facilities returned 404 for details and calendars. |
| A10–A11 · US-05 | PASS. PostgreSQL fixtures projected free, reserved, blocked and held states without exposing owner, customer or block details. Browser tests exercised date changes, slot selection and empty schedules. |
| A26–A28 · US-09 | PASS. Claims blocked and reopened slots. Pending owners could create drafts and publish only after both approvals. Cross-owner requests returned 404 with the original data preserved. |
| PostgreSQL concurrency | PASS. Overlapping slot requests produced one HTTP 201 and one HTTP 409. Two requests using the same block key both returned the original 201 response, with one claim persisted. Direct conflicting writes were rejected by PostgreSQL. |
| Django regression and Sprint 2 suites | 34/34 passed against PostgreSQL in 5.297 seconds, including all 19 Sprint 1 tests. Django system checks and the migration drift check passed. |
| Chromium regression and Sprint 2 suites | 14/14 passed in 29.4 seconds, including all 8 Sprint 1 browser tests. Covered the public filters, gallery and calendar, the pending-owner-to-admin-approval workflow, slot conflicts, blocking and release, and role denials. |
| Responsive and accessibility | Chromium layout checks passed at 390, 768, 1024 and 1440 px. Axe reported zero violations in the exercised WCAG 2.1 AA scans. Local table scrolling is available where needed. |
| Lint and build | Ruff lint and format check, ESLint, TypeScript, Vite production build and Docker Compose image builds passed. |

The upgrade reused the existing PostgreSQL volume. The three original accounts and 20 facilities were present after migration. Initial development seeding added 360 upcoming slots and one manual block. The isolated QA stack held all synthetic accounts created by automated tests. The live smoke test at port 8080 passed for six UI routes, health, catalog filtering, facility details, Almaty availability and authenticated Owner and Admin endpoints. All three application services were healthy.

## Browser screenshots

| Screen | Evidence |
| --- | --- |
| Catalog | [Desktop](../sprint-2/catalog-1440.png) · [Mobile](../sprint-2/catalog-390.png) |
| Facility details and calendar | [1440 px](../sprint-2/detail-1440.png) · [1024 px](../sprint-2/detail-1024.png) · [768 px](../sprint-2/detail-768.png) · [390 px](../sprint-2/detail-390.png) · [Dark](../sprint-2/detail-dark.png) |
| Oyna Business | [Overview](../sprint-2/owner-overview.png) · [1440 px](../sprint-2/owner-calendar-1440.png) · [1024 px](../sprint-2/owner-calendar-1024.png) · [768 px](../sprint-2/owner-calendar-768.png) · [390 px](../sprint-2/owner-calendar-390.png) · [Dark](../sprint-2/owner-calendar-dark.png) |
| Admin | [Facility review queue, dark](../sprint-2/admin-facilities-dark.png) |

The Sprint 1 screenshots were recaptured from the original running Sprint 1 build after an initial regression run reused the Sprint 1 capture flag. The Sprint 2 capture flag now writes only to the Sprint 2 evidence directory.

## Changed files

| Area | Paths |
| --- | --- |
| Data and initialization | `backend/apps/accounts/models.py`, `backend/apps/accounts/migrations/0003_user_owner_review_reason.py`, `backend/apps/facilities/models.py`, `backend/apps/facilities/migrations/0002_scheduling_and_verification.py`, `backend/apps/facilities/management/commands/seed_schedules.py`, `backend/config/settings.py`, `backend/entrypoint.sh` |
| Backend API and scheduling | `backend/apps/facilities/{management_api,schedule,scheduling_service,serializers,urls,views}.py`, `backend/config/errors.py` |
| Public frontend and navigation | `frontend/src/app/App.tsx`, `frontend/src/features/accounts/AccountPages.tsx`, `frontend/src/features/facilities/`, `frontend/src/styles.css` |
| Workspace and shared frontend | `frontend/src/features/business/`, `frontend/src/shared/{almaty,api,useResource}.ts`, `frontend/src/shared/Form.tsx` |
| Tests and evidence | `backend/apps/facilities/tests.py`, `backend/apps/facilities/test_sprint_2.py`, `frontend/tests/sprint-2.spec.ts`, `docs/sprint-2/` |
| Documentation | `README.md`, `API_CONTRACT.md`, `ARCHITECTURE.md`, `SPRINT_2_REPORT.md` |

## Startup and verification

Run from the repository root:

```bash
python scripts/init-local-env.py
docker compose up --build -d --wait
docker compose ps
curl -fsS http://localhost:8080/api/v1/health/
```

Use [catalog](http://localhost:8080/facilities), [Oyna Business](http://localhost:8080/owner), and [admin verification](http://localhost:8080/admin/owners). The local demo emails are `player@demo.example.test`, `owner@demo.example.test` and `admin@demo.example.test`. Retrieve the shared local demo password with `sed -n 's/^OYNA_DEMO_PASSWORD=//p' .env`. To extend upcoming sample schedules after the initial window, run `docker compose exec -T backend python manage.py seed_schedules`.

Backend and browser verification with a separate, temporary QA database:

```bash
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml up --build -d --wait
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml exec -T backend python manage.py check
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml exec -T backend python manage.py makemigrations --check --dry-run
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml exec -T backend python manage.py test --verbosity 2
(
  cd frontend
  npm ci
  npm run lint
  npm run build
  export PLAYWRIGHT_BROWSERS_PATH=/tmp/oyna-playwright
  npx playwright install chromium
  OYNA_DEMO_PASSWORD="$(sed -n 's/^OYNA_DEMO_PASSWORD=//p' ../.env)" OYNA_SPRINT_2_SCREENSHOTS=1 npm test
)
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml stop
```

Python lint and format checks use Ruff 0.17.6:

```bash
python -m venv backend/.venv
backend/.venv/bin/pip install ruff==0.17.6
backend/.venv/bin/ruff check backend scripts
backend/.venv/bin/ruff format --check backend scripts
```

## Known limitations and Sprint 3 prerequisites

- Scheduling uses a single daily working-hours window. Overnight and per-weekday schedules are outside the current implementation. Photos are curated local assets. Real coordinate links depend on an owner-supplied location and a separate map tab.
- The live demo writes only owner blocks. Reserved and match-held states are read projections verified using PostgreSQL QA fixtures. The next sprint needs the private booking service to create a claim and booking atomically under the established lock order. Match publication and payments remain on their later sprint roadmap.
- Sprint 3 should add authoritative price snapshots, idempotent booking and cancellation, ownership-scoped history, the two-hour Almaty cancellation boundary and the ten concurrent PostgreSQL conflict trials required by the QA plan.
- Formal team acceptance, Jira setup, manual screen-reader testing and additional browser engines remain pending.

