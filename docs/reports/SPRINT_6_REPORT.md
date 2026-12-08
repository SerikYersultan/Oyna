# Oyna 2.0 | Sprint 6 report

## 1. Reconciled backlog and provisional estimates

Sprints 1–4 delivered US-01–US-12. Sprint 5 delivered R2-01 (matching), R2-03 (private splits), and R2-04 (flexible pricing). The Jira import still lists those candidates at their original planning status. The table reconciles the actual codebase with the remaining work. Administration and localization extend the approved prototype and current sprint brief. The identifiers for these two increments are local tracking IDs.

| Track | Existing baseline | Sprint 6 acceptance criteria | Provisional SP |
|---|---|---|---:|
| R2-02 | Taxonomy, catalog filters, venue coordinates, booking and tariff engine | Six sports across Almaty, Astana and Shymkent. Each supports private reservations. Football alone uses ten-player open matches. Location has map and address fallbacks. | 5 |
| R2-05a | Owner reservations and verified database ledgers | Scope SQL aggregates by venue and Almaty date. Correct counts, values, occupancy denominators, cancellation, repeat use, and match and mock ledger metrics. | 8 |
| R2-05b | Owner navigation and design tokens | Usable accessible charts, heatmap, facility comparisons and authorized CSV. Admin totals support platform scope. | 5 |
| R2-06 | Immutable booking and match snapshots | Only completed eligible bookings permit one review per player and booking. Editing, removal, owner replies, reporting, moderation and visible-only averages work. | 8 |
| R2-07 | Existing transactional services and match worker | Business events write private deduplicated in-app notifications. Read state, preferences and a repeat-safe upcoming reminder are supported. | 8 |
| S6-ADMIN | Owner and venue approval queues | Admins can inspect users, bookings, ledgers, reviews and complaints. Sensitive writes require confirmation and an audit record. Suspension preserves active and historical business data. | 8 |
| S6-LOCALE | Premium Hybrid layout and persistent theme | English, Russian and Kazakh navigation and workflows, locale-aware formatting, persisted settings, and discovery across sports and community. | 8 |
| | | **Total provisional estimate** | **50** |

These engineering estimates preceded implementation. Team estimation and formal acceptance are separate milestones.

## 2. Implemented workflows and acceptance

| Track | Demonstrable workflow | Checks |
|---|---|---|
| R2-02 | Use the homepage sport shortcuts or city and sport filters, open a venue and complete a private reservation. Sample locations use an illustrative map with an address. | A69, A71 |
| R2-05 | Filter the Business or Admin dashboard by Almaty date and venue. Inspect booking value, occupancy, match outcomes and mock ledger activity. Download scoped CSV. | A60–A63 |
| R2-06 | Review an eligible reservation, reply as the venue owner, report the review, and resolve it in Admin. Visible ratings update after editing and moderation. | A64–A65 |
| R2-07 | Review private in-app activity, mark items read or unread, and choose which future notices to receive. The worker records upcoming reservation reminders. | A66–A67, A70 |
| S6-ADMIN | Use the overview and paginate approvals, users, bookings, ledgers, reviews, reports and audit history. Suspend or reactivate an account after confirmation. | A65, A68, A70 |
| S6-LOCALE | Switch English, Russian and Kazakh from the header. The browser remembers the language and theme. Venue, review and team text stays as entered. | A71–A72 |

## 3. Analytics metric definitions

All date filters are inclusive Almaty calendar dates. SQL uses an inclusive lower timestamp and an exclusive end timestamp at the following local midnight. A period spans at most 92 days. The dashboard includes labeled sample records in development.

| Metric | Definition |
|---|---|
| Total, confirmed and completed bookings | Count reservation rows whose scheduled start falls in the range. Confirmed counts stored `CONFIRMED` bookings. Completed is the confirmed subset whose claim has ended at report time. A confirmed ten-player match contributes one booking. |
| Cancelled bookings and cancellation rate | Count `CANCELLED` records by scheduled start, divided by total reservation records for the period. The cancellation event date does not move the booking to another period. |
| Booking value | Sum immutable KZT totals for confirmed bookings by scheduled start, including completed bookings. Cancelled amounts are excluded. The daily trend uses the same measure. |
| Owner earnings estimate | Gross value of completed reservations in the range before costs, fees or taxes. This estimate measures booked activity. Owner payouts and platform revenue are untracked. |
| Occupancy | Minutes covered by active confirmed booking claims within published slots divided by published minutes less overlapping active owner blocks. The slot and claim intervals are clipped to the range and split by Almaty hour. Open holds remain offered time and do not count as booked time. |
| Peak and off-peak utilization | Apply the occupancy formula within 17:00–22:00 Almaty hours or the remaining hours. This reporting window is independent of tariff rule names and priorities. Weekly heatmap cells group by weekday and hour. |
| Match confirmation and expiration | Count each published match by scheduled kickoff. Each outcome rate divides its terminal count by confirmed plus expired matches. Open matches appear in a separate count. |
| Recovered-slot value | Count actual confirmed open-match bookings and sum their immutable reservation totals in the period. No incremental-revenue or avoided-loss multiplier is applied. |
| Repeat customers | Unique Players with a confirmed reservation in scope. Include the private organizer and paid co-participants of a confirmed match. Count players with two or more distinct booking IDs for the repeat rate. Split-only payers do not become booking customers. |
| Mock payments and refunds | Count intake and refund event rows by the time the ledger recorded them. Keep match and split ledgers independent. Report success value, refund value and net simulated value. Failure counts use recorded failure events. No intent balance or reservation snapshot is added to this ledger volume. |

A zero denominator produces a null rate, shown as a dash. Historical occupancy uses retained published schedules and active blocks. The operational model does not maintain time-versioned slot publication history.

## 4. Verified reviews and moderation

- Eligibility requires a completed confirmed reservation with an unreleased claim. Private booking organizers and paid players in confirmed group matches are eligible. The API derives the author from the session. PostgreSQL allows one review per booking and author.
- Ratings are integers from one to five. Feedback and owner responses have a 1,000-character limit and render as plain text. The public author label uses a published display name or “Verified player.”
- Authors may edit visible or hidden reviews and remove their own reviews. Hidden edits stay hidden. Removal is final, retains history and does not restore the review entitlement. Authorized venue owners may write or update an owner response on visible reviews without access to rating edits.
- A user can report a published facility or another user's visible review. There is one open report per reporter and target. Admin decisions to hide, restore, remove, resolve or dismiss require confirmation and a reason. Public aggregates and sorting use visible rows only.

## 5. Notifications and the scheduler

The domain services insert inbox records in the same PostgreSQL transaction as bookings, match outcomes, mock ledger events, team and split invitations, team application decisions, approvals and review moderation. Recipient plus event key is unique. Rolled-back operations leave no notification. The inbox supports pagination, unread counts, single and bulk read updates, and per-event preferences. Preferences apply to future events and preserve inbox history.

The existing Compose worker keeps its five-second match expiry loop and checks reminders once per minute. It batches recipient lookups and notification inserts. A confirmed booking with a start in the next 24 hours can produce one reminder per eligible recipient. It locks the affected rows with `SKIP LOCKED` and uses the same deduplication constraint. The healthy heartbeat follows successful worker passes. In-app delivery uses the existing authenticated session.

## 6. Administrative permissions and audit

The Admin workspace requires an active staff account with the Admin role. The API checks the caller’s role on every staff route. Approval routes retain their existing request shapes and staff-only behavior. When staff take a significant action, the transaction records the actor, target, previous and new state, reason and timestamp.

Suspension revokes prior sessions by incrementing an account authentication epoch. Reactivation requires new sign-in for revoked sessions. Suspending a venue owner removes its venues from public discovery through the existing eligibility rules. Committed bookings, claims, membership history, payment records and refund history are retained. Bookings and paid participation remain valid. Pending payments can be recovered after reactivation where the original deadline still allows it. Unfinished matches still expire through the worker. Staff accounts are protected from this interface.

## 7. Catalog, geography and localization

Football, basketball, volleyball, tennis, padel and badminton are available in Almaty, Astana and Shymkent. The deterministic seed adds 18 fictional facilities, six in each city, alongside the 20 original Almaty venues. The underlying private booking, claims and pricing workflow is shared. Ten-player 5v5 publishing remains restricted to venues with football and a 60-minute slot. Sport-specific illustrations and amenities identify the conditions of fictional courts.

Owner-supplied coordinates for real listings open an attributed OpenStreetMap link in a new tab. The address and local illustrated placeholder remain available without a network map request. [OpenStreetMap copyright and attribution](https://www.openstreetmap.org/copyright)

English, Russian and Kazakh share a centralized translation dictionary. Locale formatting applies to KZT and displayed dates while Asia/Almaty remains the business timezone. The browser persists language and theme. User-entered names, venue descriptions, reasons and review text retain their original language.

## 8. Migrations and API endpoints

| Migration | Change |
|---|---|
| `accounts.0004_user_auth_epoch` | Revokes prior sessions on suspension while preserving existing account records. |
| `operations.0001_initial` | Review, complaint, notification, preference and audit tables with state and uniqueness constraints. |
| `matches.0002_paymentevent_match_ledger_event_time` | Indexes match payment event time for range reports. |
| `splits.0003_splitevent_split_ledger_event_time` | Indexes split payment event time for range reports. |

New endpoints cover scoped analytics and CSV, facility reviews, owner responses, complaints, inbox and preferences, and staff inspection and moderation. Request shapes and access rules are in the [Sprint 6 API contract](../api/API_CONTRACT.md#sprint-6--operations-community-trust-and-catalog-expansion).

## 9. Actual backend, browser and regression results

| Check | Observed result |
|---|---|
| PostgreSQL | **102/102 passed** in 18.758 seconds on the final build. This includes 91 prior tests and 11 Sprint 6 tests. All ten two-connection same-slot trials returned one HTTP 201 and one HTTP 409. Match settlement, expiry, split retries and concurrent pricing regressions also passed. [PostgreSQL output](../sprint-6/postgresql-regression.txt) |
| Chromium | **31/31 passed**. The 26 Sprint 1–5 regressions passed in 1.3 minutes. The five Sprint 6 workflows passed in 18.5 seconds on the final build. The suites used independent local QA fixtures. [Chromium output](../sprint-6/chromium-regression.txt) |
| UI and accessibility | No page-level horizontal overflow on the exercised major views at 390, 768, 1024 and 1440 px. The selected light, dark and localized pages had no axe violations for the tested WCAG tags. The review dialog passed initial keyboard-focus and safe text checks. |
| Static and build checks | Ruff lint and formatting, ESLint, TypeScript and the Vite production build completed. Django system checks passed, migration drift reported no changes, and migrations were applied. |
| Persistent database and local runtime | A custom-format PostgreSQL backup had a readable archive index. Before seeding Release 2 data, all eight checked entity counts matched across migration. Repeating the seed left the demo review, complaint, notification, invitation, booking and match ledger counts unchanged. All four Compose services remained healthy at port 8080. [Local smoke output](../sprint-6/local-smoke.txt) |

The browser runs caught an inaccessible count label, a missing paginated approval route and review dialog focus and star semantics. Those defects were corrected. The final run preserved the existing sign-in throttle by separating the legacy fixture from the Sprint 6 fixture.

## 10. Security and performance verification

PostgreSQL analytics return aggregated rows in a single statement snapshot. Booking, schedule, match and ledger scans are scoped before aggregation. Each published slot produces only overlapping hour rows, and no raw member or payment records leave the analytics API. Daily reports are date-bounded. Facility comparisons show up to 100 rows in JSON and use CSV for the complete authorized result. Existing booking interval and ledger constraints remain in use.

The 38-day sample SQL profile recorded owner execution of 141.22 ms and platform execution of 1,495.16 ms before optimization. The transaction-local JIT setting reduced those measured execution times to 6.95 ms and 5.87 ms respectively on the same local fixture. These are local sample timings, with no load-test throughput implied. [SQL plan measurements](../sprint-6/query-plan.txt)

Tests exercised cross-owner analytics denial, authorization on staff routes, CSRF, revoked sessions, repeat-safe events, transaction rollback and rendering review input as text. Review authors are loaded in one batch. Staff record APIs paginate, and split-intent inspection returns the latest 20 ledger entries per intent. The PostgreSQL constraints enforce rating bounds, per-booking review uniqueness and one open complaint per reporter and target.

| Changed area | Paths |
|---|---|
| Operations backend | `backend/apps/operations/` |
| Existing service integration | `backend/apps/accounts/`, `backend/apps/bookings/services.py`, `backend/apps/community/views.py`, `backend/apps/facilities/management_api.py`, `backend/apps/matches/`, `backend/apps/splits/`, `backend/config/{settings,urls}.py` |
| Frontend | `frontend/src/features/operations/`, `frontend/src/features/reviews/`, catalog and checkout pages, app navigation, shared form and locale helpers, `frontend/src/shared/translations.ts`, shared styles and `frontend/public/art/court-*.png` |
| Tests and handoff | `frontend/tests/sprint-6.spec.ts`, `docs/sprint-6/`, `README.md`, `ARCHITECTURE.md`, `API_CONTRACT.md`, `QA_PLAN.md`, `RELEASE_2_SUMMARY.md` |

## 11. Rendered Chromium screens

| Interface | Captures |
|---|---|
| Homepage and venue | [Homepage](../sprint-6/homepage-1440.png) · [Astana padel venue](../sprint-6/padel-venue.png) |
| Multi-sport catalog and language | [390 px](../sprint-6/catalog-390.png) · [768 px](../sprint-6/catalog-768.png) · [1024 px](../sprint-6/catalog-1024.png) · [1440 px](../sprint-6/catalog-1440.png) · [Russian](../sprint-6/catalog-russian.png) · [Kazakh dark](../sprint-6/catalog-kazakh-dark.png) |
| Analytics and heatmap | [390 px](../sprint-6/analytics-390.png) · [768 px](../sprint-6/analytics-768.png) · [1024 px](../sprint-6/analytics-1024.png) · [1440 px](../sprint-6/analytics-1440.png) · [Dark](../sprint-6/analytics-dark.png) · [Comparison](../sprint-6/facility-comparison.png) |
| Reviews | [390 px](../sprint-6/reviews-390.png) · [768 px](../sprint-6/reviews-768.png) · [1024 px](../sprint-6/reviews-1024.png) · [1440 px](../sprint-6/reviews-1440.png) · [Dark](../sprint-6/reviews-dark.png) · [Submission dialog](../sprint-6/review-submission.png) |
| Notification center | [390 px](../sprint-6/notifications-390.png) · [768 px](../sprint-6/notifications-768.png) · [1024 px](../sprint-6/notifications-1024.png) · [1440 px](../sprint-6/notifications-1440.png) · [Preferences](../sprint-6/notification-preferences.png) |
| Admin overview | [390 px](../sprint-6/admin-390.png) · [768 px](../sprint-6/admin-768.png) · [1024 px](../sprint-6/admin-1024.png) · [1440 px](../sprint-6/admin-1440.png) · [Dark](../sprint-6/admin-dark.png) |
| Admin actions | [User search](../sprint-6/admin-users.png) · [Suspension](../sprint-6/admin-suspend.png) · [Review moderation](../sprint-6/review-moderation.png) · [Complaints](../sprint-6/complaints.png) · [Facility verification](../sprint-6/admin-facilities.png) |
| Admin inspection | [Bookings](../sprint-6/admin-bookings.png) · [Mock payments](../sprint-6/admin-mock-payments.png) · [Audit](../sprint-6/admin-audit.png) |

## 12. Limitations and unresolved issues

- The catalog, match, and analytics fixture data are synthetic. An external map opens only from validated coordinates, and the in-app location panel retains the address.
- Historical occupancy reflects the published schedule and active blocks available at report time. It cannot recover the original capacity of edited or withdrawn slots.
- The pilot stores source-language reviews and teams and uses a browser-level language preference. Locale wording still needs native-speaker review. Unmapped API errors fall back to a localized general message.
- Vite reported a 574.42 kB minified JavaScript bundle (157.51 kB gzip) that includes the language dictionaries. The production build completes with a chunk-size advisory. Locale and workspace code splitting can be evaluated before hosting.
- The suspension policy preserves commitments and leaves operational follow-up to staff. The product does not provide an override that silently cancels existing bookings.

## 13. Startup and demonstration

```bash
python scripts/init-local-env.py
docker compose up --build -d --wait
docker compose exec -T backend python manage.py seed_sprint6
docker compose ps
curl -fsS http://localhost:8080/api/v1/health/
```

The fixture command requires the local demo and mock-payment flags. Demo passwords come from the ignored `.env` file under `OYNA_DEMO_PASSWORD`. Open [Oyna](http://localhost:8080) and use these accounts.

| Account | Workflow |
|---|---|
| `sprint5.captain@example.test` | Search Astana/Padel, review the completed sample reservation on the seeded venue, or use Notifications to see booking and reminder activity. |
| `sprint5.player@example.test` | View the seeded team and split invitations. |
| `owner@demo.example.test` | Open Business Analytics or the venue review page to respond. |
| `admin@demo.example.test` | Open the Admin overview, approved facility queues, sample reports and mock-payment records. |
| `match-player-01@demo.example.test` | See the ten-player match confirmation and the incomplete match's mock refund. |

### Reproduce the automated checks

From the repository root, use a separate temporary QA stack. Stopping this stack clears its configured tmpfs fixture storage. The persistent application database on port 8080 is independent.

```bash
qa() { docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml "$@"; }
qa up --build -d --wait
qa exec -T backend python -u manage.py test --verbosity 2
qa exec -T backend python manage.py check
qa exec -T backend python manage.py makemigrations --check --dry-run
qa exec -T backend python manage.py migrate --check
qa exec -T backend python manage.py demo_matches --run
qa exec -T backend python manage.py seed_sprint5
export OYNA_DEMO_PASSWORD="$(sed -n 's/^OYNA_DEMO_PASSWORD=//p' .env)"
export PLAYWRIGHT_BROWSERS_PATH=/tmp/oyna-playwright
(cd frontend && npm run lint && npm run build)
(cd frontend && npm test -- tests/sprint-[1-5].spec.ts --reporter=line)
qa stop
qa up -d --wait
qa exec -T backend python manage.py seed_sprint6
(cd frontend && OYNA_SPRINT_6_SCREENSHOTS=1 npm test -- tests/sprint-6.spec.ts --reporter=line)
qa stop
```

The Playwright path assumes Chromium has been installed there through the project's pinned Playwright package.

## 14. Final QA and deployment prerequisites

Record formal team acceptance and gather the TSIS player, owner and operator evidence separately. Review native-language terminology, supported device coverage, accessibility with assistive technology, non-demo observability and backup/restore. Validate retention and privacy decisions and acquire real venue data and publication approval before exposing an environment publicly. Keep local fixture and mock-payment configuration separate from any future hosted settings. Disable demo seeding for a hosted environment and verify HTTPS, secure sessions, backups and worker monitoring before launch.
