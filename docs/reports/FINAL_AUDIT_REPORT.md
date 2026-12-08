# Oyna 2.0 final polish and release readiness

Audit environment: local Docker Compose, PostgreSQL 17, Node.js 26.13.1, Python 3.14.10, Chromium and Asia/Almaty, 1 December 2026. The audit covers the existing implementation across all six sprints. Team acceptance, live operator feedback and deployment authorization remain pending.

## Findings and fixes

| Severity | Verified finding | Change |
| --- | --- | --- |
| High | The original Nginx and PostgreSQL pins predated upstream security releases. The runtime scan also found critical entries in the images and an obsolete Go runtime in the PostgreSQL privilege-drop helper. | Upgraded to Nginx 1.30.8 and PostgreSQL 17.12. Production PostgreSQL runs directly as `postgres` and omits the unused helper. Removed Python's unused runtime installer and its bundled dependencies. See the runtime inventory for residual entries. [Nginx advisories](https://nginx.org/en/security_advisories.html) · [PostgreSQL 17.12 notes](https://www.postgresql.org/docs/17/release-17-12.html) |
| High | The original Compose environment ran with development cookie and seed settings. There was no independent HTTPS deployment profile. | Added separate Compose and Django production settings with a distinct database, explicit hosts and origins, secure cookies, TLS and mock opt-in. The isolated HTTPS browser run exposed an inlined Manrope font blocked by CSP. The build now serves all font subsets from same-origin assets. |
| Medium | The CSV exporter stripped leading control characters before detecting them. Spreadsheet applications interpret certain formula and control prefixes. | Escape leading controls and formula prefixes, including common full-width variants. Retain correct CSV quoting and keep the export owner-scoped. |
| Medium | A caller could file reports across many targets in succession, and the development proxy allowed larger JSON bodies than the intended API limit. | Rate-limit new reports to twelve per account per fifteen minutes. Preserve existing-report retries. Bound request bodies at the edge and added production IP throttling. |
| Medium | A split settlement replay could return a stored successful receipt after mock mode was disabled. | Apply the feature flag before receipt lookup. The original event remains in history. Added a regression for replay with the flag disabled. |
| Medium | Running the match fixture again after an expired fixture could reuse a historical slot and collide with the old idempotency key. | Avoid historical fixture slots while keeping unused open fixture reuse. Verified terminal and open fixtures can coexist and preserve their histories. |
| Medium | The env initializer created its target before reading the template. Missing or invalid input could leave an empty file. | Validate before writing and publish a complete private file atomically. Report an existing invalid file without modifying it. |
| Low | Mobile filters displaced the catalog and some workspace tabs scrolled out of sight. | Added keyboard-operated advanced filters, persistent visible search, focus on results after filters, active counts and horizontally scrolling workspace navigation. Venue imagery now loads on demand with WebP derivatives for the fictional multi-sport assets. |
| Low | Generic route titles, a workspace path ending with a slash, review placeholder names and raw match field errors degraded navigation or localization. | Added precise localized titles, canonical routes, separate anonymous review attribution, localized errors and explicit labels for disabled pricing, sample matches and cancelled bookings. User-entered text retains its original language. |
| Low | Occupancy and review labels could be read as immutable history or physical attendance. | Added visible notes explaining current retained scheduling data and completed reservation eligibility. Separate booking value, the gross owner estimate, mock cash volume/refunds and untracked platform revenue. |

## Authorization and transaction review

- Reviewed the writable paths for registration, sign-in and logout, owner/facility verification, facility schedules, reservations, match publication and participation, payment simulation, teams, price rules, split shares, reviews, reports, notifications and staff decisions. Sensitive reads are actor-scoped for reservation history, payment intents, private profiles, split shares and inboxes. Analytics and staff inspection use explicit role and facility scope. The auth API returns no passwords, session values or private payment credentials. The TLS proxy strips client-supplied forwarded identity and scheme.
- Core booking and financial operations retain PostgreSQL's interval exclusion and uniqueness constraints, actor-scoped idempotency records and the existing Player → Owner → Facility → dependent row lock order. Expiration holds the Owner, Facility, Match and Claim in that order. Cancellation and split refunds share the booking lock. Pricing updates serialize with quote confirmation. Privilege checks and stored source-language review rendering are covered by automated tests.
- Suspension revokes the account's active session epoch and prevents new authenticated operations by the suspended actor. Booking, membership and ledger history stays intact. Already-started group workflows can continue for eligible participants while publication and join visibility follow owner/facility approval and active-account checks. Worker expiration can still release the hold and refund paid places. Staff should investigate unintended holds and outstanding private share collections. No separate automatic administrative settlement policy was introduced.
- Owner analytics use booked versus offered minutes, with published intervals and active owner blocks. Historical figures depend on retained slot and block state. Booking value uses immutable snapshots, while payment/refund volumes use their event date and ledger only. Observed confirmed open-match bookings supply the recovered-slot metric. The owner-earnings number is a gross estimate of completed booking value. Ratings refer to completed reservations with eligible participants and visible moderation state. Physical attendance is unmeasured. [Metric definitions and eligibility](SPRINT_6_REPORT.md#3-analytics-metric-definitions)

## Performance evidence

| Measurement | Baseline | Candidate |
| --- | ---: | ---: |
| Vite initial JavaScript, decimal kB | 574.42 | 465.74 |
| Vite initial JavaScript gzip, decimal kB | 157.51 | 136.74 |
| Initial JavaScript over HTTP with browser compression accepted | 574,424 B | 166,047 B |
| Initial JavaScript over HTTP with browser compression accepted | 574,424 B | 166,047 B |
| Five multi-sport venue cover assets | 281,743 B PNG | 67,956 B WebP |
| Homepage city + sport GETs, cold Chromium at 390 px | 3 | 1 |
| Distinct first-page venue image requests without scrolling, 20 cards | 7 | 4 |
| 92-day analytics, median of seven warm execution samples | 17.201 ms, existing predicate | 17.280 ms, alternative range predicate |

Captured the Vite builds directly and measured the Chromium requests over loopback. The alternate analytics plan produced the same aggregates on 38 venues, 745 slots and 9 claims in a single read-only snapshot. It used 2,230 shared hits compared with 2,242 in the existing plan, and did not materially improve execution time. The existing SQL and indexes remain in use. The scope is a pilot dataset. No production throughput or latency claim is implied. [SQL plan sample](../final-audit/postgresql-analytics.txt) · [Browser requests](../final-audit/browser-network.txt)

## Changed areas

| Area | Files |
| --- | --- |
| Public discovery and shared UX | `frontend/src/app/App.tsx`, facility Search, Facilities and Detail, match Discovery, match card and pricing status, booking image components, `frontend/src/shared/VenueImage.tsx`, style tokens/layout CSS and five WebP assets |
| Localization and role workspaces | `frontend/src/shared/{translations,api}.ts`, `frontend/scripts/check-translations.mjs`, owner/admin navigation and verification, inbox link and notifications, analytics, reviews and split visibility |
| Backend safeguards and fixtures | `backend/apps/accounts/security.py`, operations reviews, analytics and tests, match worker and demo command, split service, taxonomy lookup command and QA tests |
| Shipping configuration | `frontend/{Dockerfile,nginx.conf,vite.config.ts}`, `backend/Dockerfile`, `backend/config/settings_production.py`, `compose.yaml`, `compose.production.yaml`, `deployment/`, `.github/workflows/qa.yml` |
| Reproducibility and evidence | `scripts/{init-local-env,package-source}.py`, initializer tests, Playwright suites, `docs/final-audit/`, README, API contract, architecture, QA plan and review and deployment deliverables |

## Dependency and deployment verification

The npm registry audit found zero advisories in 222 lockfile dependencies. PyPI returned no advisory or yanked marker for the eight exact versions queried. Trivy 0.76.2 used its 1 December 2026 advisory database to scan the built images. Its counts are package/advisory entries, so the same CVE may appear against several packages. Upgraded the available Alpine OpenSSL, zlib and libxml2 packages and Debian libzstd. Removed pip and its vendored libraries from the Python runtime and removed the obsolete privilege-drop helper from the production PostgreSQL image.

| Image | Baseline critical / high | Final critical / high |
| --- | ---: | ---: |
| Nginx | 1 / 64 | 0 / 0 |
| Django / worker | 0 / 59 | 0 / 53 |
| PostgreSQL production candidate | 16 / 160 | 0 / 0 |

The 53 remaining high entries represent 13 distinct advisories in the pinned Debian Python base, including util-linux, OpenSSL and other operating-system packages. The advisory database listed no fixed version for these entries in the scanned target. Their application reachability remains to be assessed. The scans are point-in-time evidence for the stated scope. [npm result](../final-audit/npm-audit.json) · [PyPI result](../final-audit/pypi-audit.json) · [Runtime details](../final-audit/runtime-vulnerability-summary.txt)

The four production-profile services started on isolated loopback HTTPS. Django's deployment check reported two warnings for its intentionally deferred HSTS subdomain and preload policies. Verified CSRF denial for an untrusted origin, Secure and HttpOnly session and CSRF cookies, generated HTTPS headers, strict CSP on the browser flow, a rejected unknown host and a restricted database role. Both demo flags are required to enable simulation. The restored Bookworm fixture matched the source's 32 migrations, 38 facilities, 8 bookings and 4 matches in a new Alpine database. [Production evidence](../final-audit/production-checks.txt) · [Runtime route inventory](../final-audit/api-endpoints.txt)

The development application remains on its original `oyna_postgres_data` volume. PostgreSQL advanced from 17.10 to 17.12 on the same Bookworm family. A protected full backup was catalog-checked before the update. Compared persisted record counts, exclusion index definitions and active-claim conflicts before and after the upgrade. Counts and definitions matched and zero conflicting claims were found. PostgreSQL's 17.11 reindex advisory concerns floating-point GiST opclasses and the specific 17.12 recommendations were reviewed against the existing UUID, integer and range exclusions. [Local checks](../final-audit/local-checks.txt) · [PostgreSQL minor upgrade notes](https://www.postgresql.org/docs/17/release-17-11.html#RELEASE-17-11-MIGRATION)

## Interface and locale evidence

| Surface | Rendered evidence |
| --- | --- |
| Public discovery | [Home](../final-audit/home.png) · [Login](../final-audit/login.png) · [Venue](../final-audit/venue.png) · [Community](../final-audit/community.png) · [Match discovery](../final-audit/matches.png) · [Match details](../final-audit/match-details.png) |
| Responsive catalog | [390 px](../final-audit/catalog-390.png) · [Open filters, 390 px](../final-audit/catalog-filter-panel-390.png) · [768 px](../final-audit/catalog-768.png) · [1024 px](../final-audit/catalog-1024.png) · [1440 px](../final-audit/catalog-1440.png) |
| Player | [Checkout](../final-audit/player-checkout.png) · [Bookings](../final-audit/player-bookings.png) · [Split groups](../final-audit/player-splits.png) · [Dark inbox](../final-audit/player-notifications-dark.png) |
| Business | [Facilities](../final-audit/owner-facilities.png) · [Schedule](../final-audit/owner-calendar.png) · [Reservations](../final-audit/owner-reservations.png) · [Matches](../final-audit/owner-matches.png) · [Dark pricing](../final-audit/owner-pricing.png) · [Dark weekly heatmap](../final-audit/owner-heatmap-dark.png) |
| Responsive analytics | [390 px](../final-audit/owner-analytics-390.png) · [768 px](../final-audit/owner-analytics-768.png) · [1024 px](../final-audit/owner-analytics-1024.png) · [1440 px](../final-audit/owner-analytics-1440.png) |
| Admin | [390 px](../final-audit/admin-overview-390.png) · [768 px](../final-audit/admin-overview-768.png) · [1024 px](../final-audit/admin-overview-1024.png) · [1440 px](../final-audit/admin-overview-1440.png) · [Dark users](../final-audit/admin-users-dark.png) · [Dark moderation](../final-audit/admin-moderation-dark.png) |
| Locale examples | [Kazakh dark catalog](../final-audit/catalog-kazakh-dark.png) · [Kazakh dark reviews](../final-audit/reviews-kazakh-dark.png) · [Russian dark admin](../final-audit/admin-users-russian-dark.png) |

Chromium captures wait for route-specific records, loaded fonts and visible image decoding. The four required widths were checked for viewport overflow. Axe used WCAG 2.0 and 2.1 A/AA rules in representative workflows, including keyboard focus inside the advanced filters and moderation confirmation dialogs. The localization script found 830 distinct literal UI phrases covered by 1,085 dictionary pairs, with explicit invariants such as brand names and attribution. The browser checks exercised English, Russian and Kazakh route titles and the preservation of synthetic names. Static key coverage and Axe results do not establish a full linguistic or accessibility certification.

Native-speaker confirmation is still needed for Russian register consistency around «бронь» and «бронирование», Kazakh booking inflection and mock-payment terminology, the formal equivalent of «пиковая загрузка», and plural wording around seats, venues and notifications. Screen reader testing and platform-specific date labels should be included when conducting user acceptance.

## Regression and reproducibility results

| Check | Actual result |
| --- | --- |
| PostgreSQL regression | **108/108 passed** in 44.338 seconds. This includes all 102 previous tests and six new cases. Ten independently connected A18 trials each produced one 201, one 409, one reservation and one active claim. Booking/block, match settlement/expiry, competing final spots, pricing and split cancellation races also passed. [Backend output](../final-audit/postgresql-regression.txt) |
| Chromium regression | **35 distinct scenarios passed**, including all 31 prior scenarios and four final audit scenarios. The Sprint 1–5 candidate run passed 26/26. On the final proxy image, a concurrent Playwright run removed shared trace files during two context teardowns. The other 24 scenarios passed, and both interrupted cases passed with an isolated artifact directory. The clean extracted archive run passed 9/9 in 49.6 seconds. [Browser output](../final-audit/chromium-regression.txt) |
| Worker and demonstrations | The ten-player fixture created one group booking. The incomplete fixture produced eight mock refunds and released its claim. A separate short-cutoff match was expired by the live worker and refunded once. [Match demo](../final-audit/ten-player-demo.txt) · [Scheduler](../final-audit/scheduler.txt) |
| Static checks and build | Ruff, ESLint, TypeScript, Vite production build, Django system check, migration drift and migration application checks passed. No new database migration was necessary. Three environment initializer tests passed. |
| Fresh archive install | Generated an isolated env from the extracted source archive and successfully built and started all four services on a new PostgreSQL database. The archive listing and content verification checked for local secret values, forbidden database files and generated caches. Both placeholder templates were present. |
| Local smoke | All four development services are healthy at [localhost:8080](http://localhost:8080). The Player booking history, Owner analytics and Admin user management loaded under their existing accounts. [Role smoke](../final-audit/local-player-owner-admin.txt) |

Acceptance evidence is mapped to US-01–US-12 and Release 2 in the [checklist](../qa/ACCEPTANCE_CHECKLIST.md). The measured conflict and match demos support the TSIS technical objectives. The [usability protocol](../qa/USABILITY_TEST_PLAN.md) contains the five-player and three-owner timed script and operator questionnaire. Recruitment, observations and sign-off remain open.

## Release decision

Local verification and an isolated HTTPS staging rehearsal are complete. Before external release, triage the residual Debian package advisories, review the target infrastructure and database permissions, obtain formal team acceptance and run the timed usability sessions and facility operator interviews. Validate real venue data, privacy and retention policies, domain HSTS settings, recovery objectives and production monitoring. The CI workflow is prepared for its first authorized hosted run. [Deployment runbook](../releases/DEPLOYMENT.md) · [Acceptance checklist](../qa/ACCEPTANCE_CHECKLIST.md) · [Usability protocol](../qa/USABILITY_TEST_PLAN.md)
