# Oyna 2.0 Sprint 5

## 1. Sprint scope and provisional estimates

The estimates below are engineering planning estimates recorded before implementation. They are provisional story points for discussion.

| Story | Testable increment | Provisional SP | Acceptance criteria |
|---|---|---:|---|
| R2-01a | Publish and discover player profiles | 5 | A player can edit a validated profile, control its visibility and find visible players by sport, city and level. Public API responses omit contact information and hidden data. |
| R2-01b | Manage and discover teams | 5 | Players can create and find a team. Only its captain can edit it. A public team page shows its recruitment information and public members. |
| R2-01c | Transition invitations and applications | 8 | The appropriate party can accept, reject or withdraw a request. Members can leave. Requests and memberships retain history. Simultaneous requests cannot create duplicate active records. |
| R2-01d | Rank compatible players | 5 | A captain receives deterministic rankings with individual score components, documented handling of missing data and stable ties. Private profiles and active members stay out of the candidate set. |
| R2-03a | Set up a private booking split | 5 | The organizer can invite eligible players and create one allocation for the reservation. Equal and custom shares add up exactly to the stored KZT price. |
| R2-03b | Simulate payment and refund shares | 8 | Invitees manage and pay their own shares. Retries create a single effect. Booking cancellation refunds paid shares atomically and preserves the ledger and original reservation. |
| R2-04a | Configure tariffs and preview venue rates | 5 | An owner can manage their own valid rate rules and see effective prices. Conflicting equal-priority rules are rejected. |
| R2-04b | Verify quotes and preserve snapshots | 5 | Availability and reservation prices use the same server-side rules. A stale quote requires reconfirmation and existing bookings, splits and matches retain their snapshot amounts. |
| | **Total** | **46** | |

Sprint 5 covers the three Release 2 candidates above. Earlier sprint acceptance and evidence remain in their respective reports.

## 2. Acceptance and implementation

| Candidate | Delivered | Acceptance checks |
|---|---|---|
| R2-01 · 23 provisional SP | Published or private player profiles, searchable player and team directories, captain-managed teams, roster and request history, ranked recommendations with per-category reasons. | A44–A49 |
| R2-03 · 13 provisional SP | Immutable equal or custom KZT shares for an existing private reservation, participant invitations and mock payments, failure retries, progress and cancellation refunds. | A50–A54 |
| R2-04 · 10 provisional SP | Owner pricing workspace, weekday and time-band rules, effective rate preview, server-side quoting and explicit checkout reconfirmation. | A55–A59 |

The [QA plan](../qa/QA_PLAN.md) contains the Given/When/Then matrix. Release 1 team acceptance and Sprint 5 user testing are separate from the engineering checks in this report.

## 3. Team and membership transitions

- A team creator holds the active Captain role. The captain can edit the team, invite published Players and review applications.
- Applications are available while recruitment is open. An invitation or application starts in **Pending**. The recipient can **Accept** or **Reject**, and the sender can **Withdraw**. Acceptance creates an active Member row in the same transaction. A terminal request remains in history.
- A member can **Leave** and may later rejoin through a new request. The previous membership keeps its exit timestamp. PostgreSQL prevents duplicate pending requests and active memberships.
- The profile starts private. Published minimal profiles show the display name and optional avatar style. The player can also publish playing information. Private contact fields remain in Accounts.

## 4. Compatibility points

| Category | Maximum | Rules |
|---|---:|---|
| City | 30 | Exact catalog city match |
| Weekly availability | 25 | Floor of 25 × matching requested windows ÷ number of requested windows |
| Skill level | 20 | 20 for the same level, 10 for an adjacent level, 0 for two levels apart |
| Positions | 15 | Floor of 15 × matching requested positions ÷ number of requested positions |
| Sport | 10 | The team's sport is in the Player's preferences |

Monday is day 0. The three Almaty windows are 06:00–12:00, 12:00–18:00 and 18:00–24:00. Values use the catalog or the published preference choices. Missing, hidden or unspecified inputs contribute zero and leave the maximum at 100. Higher totals rank first. Ties sort by case-folded display name, then UUID. The API returns per-category points and reasons. The score measures compatibility with stated preferences.

For **Demo City Rovers**, **Demo Daniyar** earns 92/100. He matches the city, both desired time windows, the level and the sport. His Forward preference matches one of the two requested positions and earns 7/15. **Demo Mira** earns 69/100 with city 30, one of two windows 12, adjacent level 10, one of two positions 7, and sport 10.

## 5. Split allocation, payment and cancellation

The organizer creates one group for their future private booking and invites one to twenty-nine other players. The organizer is included automatically. For 10,001 ₸ and three players, the equal split is 3,334 ₸ for the organizer, 3,334 ₸ for the first invitee by UUID and 3,333 ₸ for the second. Custom amounts are positive integers and must add up to the stored booking total. Terms freeze when invitations are sent.

An invited player accepts to start a payment or declines to close the share. Starting opens a pending mock attempt, followed by a simulated success or failure. A failed share can start a new numbered attempt. The actor-scoped receipt and event constraints make retries safe. The organizer sees group amounts and share states. A participant sees their own allocation and payment history.

The reservation already exists during allocation and payment. At an eligible private cancellation, one transaction releases the claim, preserves the cancelled booking, refunds every paid share once, closes unpaid intents and cancels unresolved invitations. After kickoff the split is read-only. The existing two-hour booking cancellation rule still applies. The separate open-match payment and confirmation lifecycle remains in use.

## 6. Tariff precedence and price snapshots

1. A published slot's explicit override takes precedence.
2. Otherwise, the enabled rule with the greatest priority that covers the Almaty kickoff applies.
3. The facility base rate applies when no tariff matches.

Time ranges include their start minute and exclude their end minute. Effective date boundaries are inclusive. Enabled rules cannot overlap at equal priority on the same venue, weekday, time and date range. The selected kickoff rate applies to the entire reservation. The server rounds once to the nearest KZT using half-up rounding. Catalog price filters use the base rate; availability shows the effective slot totals.

An owner or reservation write serializes through the existing Owner and Facility locks. A changed checkout quote produces HTTP 409 `PRICE_CHANGED`, shows both totals, and requires **Confirm updated price**. Existing private bookings, published matches and their shares retain the agreed amounts. Rate-only edits preserve facility verification.

## 7. Migrations and API endpoints

| Migration | Change |
|---|---|
| `community.0001_initial` | Profiles, teams, memberships and requests. Adds state checks and partial unique indexes. |
| `pricing.0001_initial` | Tariffs and a PostgreSQL GiST exclusion constraint for enabled same-priority overlaps. |
| `splits.0001_initial` | Split groups, shares, intents and event ledger with uniqueness and state checks. |
| `splits.0002_balanced_allocations` | Deferred aggregate check for exactly balanced private splits and immutable terms triggers. |

New routes are under `/api/v1/community/`, `/api/v1/bookings/{id}/split/`, `/api/v1/splits/` and `/api/v1/owner/facilities/{id}/pricing/`. The [API contract](../api/API_CONTRACT.md#sprint-5--community-private-reservation-splits-and-tariffs) records methods, payloads, permissions and errors. The [architecture](../architecture/ARCHITECTURE.md#9-sprint-5-implementation) documents the module relationships and lock order.

## 8. Actual backend and browser test results

| Verification | Observed result |
|---|---|
| PostgreSQL regression | 91/91 passed in 21.456 seconds, including the 73 Release 1 tests and 18 Sprint 5 tests. A44–A59 passed. |
| Chromium regression | 26/26 passed in 1.2 minutes, including all 21 Release 1 scenarios and the five Sprint 5 scenarios. [Chromium command output](../sprint-5/chromium-regression.txt) |
| Responsive and accessibility checks | No horizontal overflow at 390, 768, 1024 or 1440 px on discovery, team recommendations, split setup and pricing. Dark mobile captures cover discovery and pricing. The exercised light and dark routes passed their WCAG-tagged axe scans. |
| Static and build checks | Ruff lint and formatting, ESLint, TypeScript and the Vite production build passed. |
| Migration and Docker checks | Django system check passed, migration drift was clear, and all migrations were applied. The persistent database was backed up before migration. Account, facility, slot, booking and match counts matched before and after migration, before adding the demo fixtures. |
| Localhost smoke | Four Compose services healthy at `localhost:8080`. The health endpoint, twenty-venue catalog and seven UI routes returned HTTP 200. The synthetic captain, participant and owner received the expected authorized data. Running the seed twice produced the same links. [Smoke evidence](../sprint-5/local-smoke.txt) |

The initial browser regression exposed a selector that still expected the original confirmation label on a stale quote. The assertion now selects **Confirm updated price** and still verifies the revised amount. The screenshot review also found a narrow custom allocation row at 768 px. The final browser scenario checks that the player's name stays on one line beside the amount input.

## 9. Security and concurrency

Session and CSRF checks cover unsafe actions. Booking organizers, payers and venue-pricing resources are scoped to the authenticated actor. The API derives the payment amount and payer from the stored share and accepts only supported simulation actions. Matches and split payments each use their own ledger. Mock simulations require the existing explicit environment flag.

Player writes lock the actor with `FOR NO KEY UPDATE` before obtaining the venue Owner and Facility locks. They acquire Booking, Claim and split records after the venue. Foreign-key inserts can reference invited Players without fighting the actor's replay lock. Owner pricing follows Owner then Facility. Community request writes serialize on their Team row. Each new concurrency test compares PostgreSQL process IDs and checks the stored records.

| Check | Observed result |
|---|---|
| A53 simultaneous mock payment retry | HTTP 200 and 200, matching action receipts, one success event. |
| A54 payment and booking cancellation | HTTP 200 and 200. Settlement won the lock, then cancellation recorded one refund. The earlier complete backend run exercised the other order with payment 409 and cancellation 200. |
| A59 tariff update and reservation | Tariff PATCH 200 and booking POST 409 `PRICE_CHANGED`. The old quote produced neither a booking nor a claim. |
| Release 1 active slot regression | Ten attempts each returned one HTTP 201 and one HTTP 409 with one active claim and one booking. Open-match capacity, settlement, expiry and withdrawal races also passed. |

[PostgreSQL command output](../sprint-5/postgresql-concurrency.txt)

## 10. Rendered Chromium screenshots

| Interface | Captures |
|---|---|
| Player discovery | [390 px](../sprint-5/community-390.png) · [768 px](../sprint-5/community-768.png) · [1024 px](../sprint-5/community-1024.png) · [1440 px](../sprint-5/community-1440.png) · [Dark desktop](../sprint-5/community-dark.png) · [Dark mobile](../sprint-5/community-dark-390.png) |
| Player profile | [Editor](../sprint-5/profile-editor.png) · [Published profile](../sprint-5/player-profile.png) |
| Teams and recruitment | [Team directory, dark](../sprint-5/teams-dark.png) · [Team editor](../sprint-5/team-editor.png) · [Compatibility and roster](../sprint-5/team-compatibility.png) · [390 px](../sprint-5/team-compatibility-390.png) · [768 px](../sprint-5/team-compatibility-768.png) · [1024 px](../sprint-5/team-compatibility-1024.png) · [1440 px](../sprint-5/team-compatibility-1440.png) · [Requests](../sprint-5/team-requests.png) |
| Split configuration | [390 px](../sprint-5/split-config-390.png) · [768 px](../sprint-5/split-config-768.png) · [1024 px](../sprint-5/split-config-1024.png) · [1440 px](../sprint-5/split-config-1440.png) · [Review dialog](../sprint-5/split-review-dialog.png) |
| Split settlement | [Organizer progress](../sprint-5/split-progress.png) · [Mock checkout](../sprint-5/split-mock-payment.png) · [Refund, dark](../sprint-5/split-refunded-dark.png) |
| Business Pricing | [390 px](../sprint-5/pricing-390.png) · [768 px](../sprint-5/pricing-768.png) · [1024 px](../sprint-5/pricing-1024.png) · [1440 px](../sprint-5/pricing-1440.png) · [Dark desktop](../sprint-5/pricing-dark.png) · [Dark mobile](../sprint-5/pricing-dark-390.png) |
| Pricing actions | [Rule editor](../sprint-5/pricing-editor.png) · [Changed quote](../sprint-5/quote-changed.png) |

## 11. Changed files and known limitations

| Area | Files |
|---|---|
| Community and demonstration fixture | `backend/apps/community/`, including migrations, tests and `seed_sprint5` |
| Split allocation and ledger | `backend/apps/splits/`, including migrations and tests |
| Pricing | `backend/apps/pricing/`, including migrations and tests |
| Existing backend integration | `backend/apps/bookings/services.py`, `backend/apps/facilities/schedule.py`, `backend/config/settings.py`, `backend/config/urls.py` |
| New frontend pages | `frontend/src/features/community/`, `frontend/src/features/splits/`, `frontend/src/features/pricing/` |
| Existing frontend integration | `frontend/src/app/App.tsx`, `frontend/src/features/accounts/AccountPages.tsx`, `frontend/src/features/bookings/{Checkout,History}.tsx`, `frontend/src/features/business/Business.tsx`, `frontend/src/features/facilities/{Facilities,FacilityDetail}.tsx`, `frontend/src/shared/{api,Form,ResourcePanel,useMutation}.*`, `frontend/src/styles.css` |
| QA and handoff | `frontend/tests/sprint-3.spec.ts`, `frontend/tests/sprint-5.spec.ts`, `docs/sprint-5/`, `README.md`, `ARCHITECTURE.md`, `API_CONTRACT.md`, `QA_PLAN.md` and this report |

- The football pilot uses fixed weekly availability windows, standard positions and preset initials avatars. Rank calculation scores the filtered directory before pagination, which is suitable for the local pilot and would need load testing at larger scale.
- The current captain stays with the team. Captain transfer and team archival would require a separate lifecycle decision.
- A sent split keeps its roster and allocations. A decline closes the affected share, and the organizer can still use the original private booking.
- Tariffs apply at kickoff, with one weekday per rule. Bookings that cross a rate boundary use the starting rate. The edit screen supports inclusive date limits and explicit priority.
- Verification covers Chromium and selected automated accessibility scans. Real-user and operator sessions, manual screen-reader verification and formal acceptance remain pending.

## 12. Startup and demonstration

From the repository root:

```bash
python scripts/init-local-env.py
docker compose up --build -d --wait
docker compose exec -T backend python manage.py seed_sprint5
docker compose ps
curl -fsS http://localhost:8080/api/v1/health/
sed -n 's/^OYNA_DEMO_PASSWORD=//p' .env
```

The seed requires `OYNA_DEV_MODE=1`, `OYNA_DEV_SEED=1` and a development password. The mock simulation uses `OYNA_MOCK_PAYMENTS=1`. The fixture creates labeled records and reports their URLs. Repeating the command in the same fixture week preserves the records and their current states.

| Account | Demonstration |
|---|---|
| `sprint5.captain@example.test` | Captains Demo City Rovers and organizes the private split. |
| `sprint5.player@example.test` | Accepts team and split invitations, then simulates a share payment. |
| `sprint5.wing@example.test`, `sprint5.keeper@example.test` | Additional published profiles for discovery and recruitment. |
| `owner@demo.example.test` | Opens Oyna Business Pricing and previews the dated demo tariffs. |

Open [Community](http://localhost:8080/community), select Teams, open **Demo City Rovers** and sign in as the captain to see the recommendations. For split payments, open the printed split link as the invited player, accept and simulate a payment, then refresh progress as the captain. In [Business Pricing](http://localhost:8080/owner/pricing), the seed's printed date gives 7,200 ₸/hour at 10:00 and 12,451 ₸/hour at 19:00. The [README](../../README.md#demonstrate-sprint-5) includes the full walkthrough.

### Reproduce the automated verification

```bash
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml up --build -d --wait
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml exec -T backend python manage.py demo_matches --run
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml exec -T backend python manage.py seed_sprint5
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml exec -T backend python -u manage.py test --verbosity 2
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml exec -T backend python manage.py check
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml exec -T backend python manage.py makemigrations --check --dry-run
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml exec -T backend python manage.py migrate --check
cd frontend
npm run lint && npm run build
OYNA_DEMO_PASSWORD="$(sed -n 's/^OYNA_DEMO_PASSWORD=//p' ../.env)" \
PLAYWRIGHT_BROWSERS_PATH=/tmp/oyna-playwright OYNA_SPRINT_5_SCREENSHOTS=1 \
npm test -- --reporter=line
```

Use a fresh disposable QA database for a full browser run. The Playwright cache path assumes Chromium is installed there.

## 13. Sprint 6 prerequisites

- Confirm the Release 2 backlog and use team estimates for the remaining analytics, verified reviews, notifications, enhanced moderation and sports/city coverage.
- Decide which booking and mock-ledger states can feed analytics, which records count toward utilization, and how sample records will be identified.
- Define completed-booking review eligibility, notification preferences and delivery behavior, and operator moderation permissions before adding new persistence.
- Preserve the Sprint 5 community privacy, immutable price and payment-event acceptance checks in the next regression run.
