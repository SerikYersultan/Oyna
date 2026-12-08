# Oyna 2.0 — acceptance and evidence plan

Planned checks derived from the revised TSIS 6–7 pages 1–5 and Charter objectives O1–O5. These are not executed results. Use PostgreSQL for concurrency/constraint tests; SQLite is insufficient to validate PostgreSQL exclusion behavior. Seed only synthetic labeled data. Use a controllable server clock and separate DB connections/threads for concurrency, not sequential mock requests.

| Test ID / story | Fixture (Given) | Action (When) | Evidence / expected Then |
|---|---|---|---|
| A01 US-01 | no normalized email | register PLAYER, then login | one user; authenticated session |
| A02 US-01 | same email exists | register case variant | 409, one user |
| A03 US-01 | no admin grant | register ADMIN | 400, no admin |
| A04 US-02 | 20 verified active sample venues, one hidden | list | exactly 20, hidden omitted |
| A05 US-02 | no visible records | list | empty list, no hidden data |
| A06 US-03 | 8k, 12k prices | filter max 10k and Almaty football | only 8k |
| A07 US-03 | 10k, 10001 prices | max 10k | inclusive 10k only |
| A08 US-04 | visible venue with fields/photos | detail | correct stored venue |
| A09 US-04 | inactive or unverified | detail | 404 |
| A10 US-05 | free slot A, confirmed B | calendar | A bookable, B not |
| A11 US-05 | owner block A, match hold B | calendar | neither bookable |
| A12 US-06 | free future slot | reserve | one confirmed booking/claim |
| A13 US-06 | slot ended or started | reserve | rejected; no new claim |
| A14 US-06 | active block/hold | reserve | conflict; original unchanged |
| A15 US-06 | own booking start >=2h | cancel | cancelled, claim released; refund if applicable |
| A16 US-06 | start <2h | cancel | rejected; unchanged |
| A17 US-06 | other player's booking | cancel | denied; unchanged |
| A18 US-07 | free slot, two connections | simultaneous reservation | one 201, one 409; single active claim |
| A19 US-07 | 18:00–19:00 confirmed | request 18:30–19:30 | rejected; no overlap |
| A20 US-07 | 18:00–19:00 confirmed | request 19:00–20:00 | accepted |
| A21 US-07 | key already created B1 | repeat same request | original B1 only |
| A22 US-07 | old cancelled booking, no claim | reserve former time | new booking; old history retained |
| A23 US-08 | two players' bookings | request own history | only own records |
| A24 US-08 | own cancelled and confirmed | request own history | both correct statuses |
| A25 US-08 | other user's booking id | direct detail | 404, no private data |
| A26 US-09 | approved owner own free slot | manual block | block active; availability false |
| A27 US-09 | owner pending and unverified facility | publish slot | denied; after approved can publish |
| A28 US-09 | foreign-owned slot | update | denied; unchanged |
| A29 US-10 | free slot with future valid cutoff | publish match | one OPEN match and active hold |
| A30 US-10 | confirmed claim | publish match | rejected; no extra hold |
| A31 US-10 | cutoff after start | publish | 400, no hold |
| A32 US-11 | 8/10 active, open | join | one pending participation/intent, count 9 |
| A33 US-11 | already active | join again | same participation, unchanged count |
| A34 US-11 | one spot left, two players | concurrent join | one succeeds, capacity <=10 |
| A35 US-11 | terminal or cutoff reached | join | rejected |
| A36 US-11 | pending intent fails | simulate failure | released spot |
| A37 US-11 | paid participation, before cutoff | leave | released, refund once |
| A38 US-12 | 10 paid, valid hold, before cutoff | settle | confirmed, exactly one booking; same claim |
| A39 US-12 | 9 paid, before cutoff | evaluate | still OPEN |
| A40 US-12 | 8 paid, cutoff reached | expire | EXPIRED, claim released, mock refunds once |
| A41 US-12 | event already processed | repeat event | no extra ledger event |
| A42 US-12 | hold invalid/conflicting | settle | no duplicate; review flag, refund at expiry |
| A43 US-12 | confirmed with booking | retry settlement | same booking |

The matrix consolidates overlapping scenarios rather than claiming it duplicates all 47 GWT rows one-to-one. Additional architecture regression tests: CSRF, role escalation, logout cache, exact 2h cutoff, price changed, same-key different payload, late mock success, expiry-vs-payment race, manual-block-vs-private race, match-publication-vs-private race, owner deactivation, sample labels, no real card fields, health/backup restore. Execute 10 repetitions of A18 with separate transactions and assert one confirmed per run (O2); report ten successful conflict-prevention trials only if observed.

## Gates
- O1 / S2: at least 20 labeled venues, filters/details and owner availability demonstrable.
- O2 / S3: private reserve/cancel/history plus 10/10 concurrency trials.
- O3 / S4: open match publish/join/expiry/confirmation, no duplicate/capacity violation.
- O4 / MVP: all critical acceptance checks pass, >=90% of at least 30 executed tests; 4/5 player testers complete discovery + private reservation unaided within five minutes. Owner usability: >=2/3 publish slot/open match and review status unaided (Charter evaluation). Define critical set before test run: access, conflict, payment, capacity, booking consistency, data exposure. Report actual denominator, failures and fixes; do not label unexecuted checks passed.
- O5 / MVP: seek feedback from >=3 actual operators; record willingness, occupancy data availability and objections. Demo users do not substitute for real operator feedback.

## Evidence template
`Test ID | build/commit | date | tester | expected | observed | PASS/FAIL/BLOCKED/NOT RUN | defect link | evidence`.
For usability: pseudonymous tester ID, scenario, duration, hints, success and observations. For sprint review: actual accepted stories/SP, carried-over work and defects; hours recorded separately. Never invent historical results.

## Demo sequence
1. Log in as player; browse sample catalog, filter, inspect facility and choose future slot.
2. Reserve and show My Bookings; second player tries same slot, sees conflict; cancel eligible private reservation, slot reopens.
3. Owner approves demo workflow (admin approves pending owner/venue), shows manual block, publishes open match; private reservation blocked.
4. Ten synthetic player accounts join and simulate payment; show 9/10 vs 10/10; one confirmed group booking, no duplicate on replay.
5. Separate incomplete match expires using a controlled test clock or demo fixture; refunds are mock only; slot released.
6. Show unauthorized access checks and QA evidence; demonstrate responsive mobile and desktop.

## Sprint 5 acceptance matrix

| ID / story | Given / when | Then |
|---|---|---|
| A44 R2-01a | Player saves a profile or supplies invalid preferences | Valid profile persists; invalid fields and missing CSRF are rejected. |
| A45 R2-01a | Public, minimal and hidden profiles exist; browse/filter | Filters use published information, hidden profiles return 404, contact data stays private. |
| A46 R2-01b | A Player creates and edits a team; another Player tries to edit | Team is discoverable; its captain can change the configuration; unauthorized edit fails. |
| A47 R2-01c | An application is repeated, accepted, and the member leaves | One pending request, one active membership, and retained history; rejoining uses a new request. |
| A48 R2-01c | Captain invites a player; parties accept, reject or withdraw | Valid actor resolves the request; invalid actor is rejected; resolved requests stay in history. |
| A49 R2-01d | Captain ranks players with ties and missing or hidden data | Stable ordering and score breakdown; filters work and private profiles and active members are excluded. |
| A50 R2-03a | Organizer creates equal or custom shares | Exact integer sum, stable remainder, one immutable group, duplicate allocation rejected. |
| A51 R2-03b | Payer and unauthorized actors attempt to view or simulate | Correct visibility, own intent only, required CSRF and mock flag; injected payer and amount rejected. |
| A52 R2-03b | Payment fails, retries, then booking is cancelled | Attempt history persists; paid shares refunded exactly once; open intents close with claim release. |
| A53 R2-03b | Independent PostgreSQL connections retry the same successful payment | Same action receipt and exactly one success; reservation and claim unchanged. |
| A54 R2-03b | Payment success and booking cancellation race | No net payment remains. Ledger and original booking stay consistent. |
| A55 R2-04a | Another owner attempts pricing changes; invalid limits are submitted | Cross-owner writes fail, and invalid rules and missing CSRF are rejected. |
| A56 R2-04a | Rates include base, weekday/weekend, peak, off-peak and dates | Highest applicable priority wins at the correct times and dates. Disabled rules are ignored. |
| A57 R2-04a | Time and date ranges overlap at equal priority | API and PostgreSQL reject the tie; adjacent time ranges are accepted. |
| A58 R2-04b | Tariff changes between checkout and confirmation and after a booking | Explicit reconfirmation; immutable booking, match and split prices; published slot overrides are honored. |
| A59 R2-04b | Independent PostgreSQL connections reserve and change tariff concurrently | The reservation keeps the prior validated quote or fails with `PRICE_CHANGED` and no records. |

Run the Sprint 1–4 tests and Sprint 5 tests against PostgreSQL and real Chromium. Sprint 5 browser coverage includes profile validation, captain and player flows in separate sessions, custom split payment and cancellation, stale quote reconfirmation, responsive overflow checks at 390/768/1024/1440 px, and selected light/dark axe scans. Save browser captures separately under `docs/sprint-5/`. Record automated results separately from any team acceptance or usability work.

## Sprint 6 acceptance matrix

| ID / track | Given and when | Expected |
|---|---|---|
| A60 R2-05 | Confirmed, completed and cancelled reservations cross local dates | Booking metrics use scheduled start, snapshot KZT and an exclusive next-day boundary. |
| A61 R2-05 | Published, withdrawn, blocked and booked intervals overlap report hours | Minutes are clipped to the local hour, occupied proportions use offered minutes, and peak and off-peak reconcile. |
| A62 R2-05 | Owners and staff request empty, invalid and cross-owner reports and CSV | Null zero-denominator rates, 400 invalid bounds, 404 out-of-scope venue, protection against spreadsheet formulas. |
| A63 R2-05 | Group booking, multiple players and two simulated ledgers | Count one booking, track exact success/refund values by event date and exclude share double-counting. |
| A64 R2-06 | Completed private booking and paid confirmed match participation plus ineligible rows | Only eligible Players can create one valid rating for their own booking. |
| A65 R2-06 | A review is edited, answered, reported, hidden or removed | Author/owner/admin permissions hold, visible rating averages recalculate, and moderation records an audit event. |
| A66 R2-07 | A booking request repeats and another transaction rolls back | One private notice, no rollback leak, receipt protection, and persistent read/preference controls. |
| A67 R2-07 | Worker passes repeat inside and outside the reminder window | One reminder per eligible recipient. Cancelled and elapsed bookings do not receive reminders. |
| A68 S6-ADMIN | Staff suspend/reactivate a player with a booking | Confirmation and CSRF are required, existing sessions stay revoked, two audit rows and the booking remain. |
| A69 R2-02 | City and sport scope differs from the original football pilot | Private reservation works for a non-football venue and ten-player publishing rejects it. |
| A70 R2-07 | Simulated payment and approval outcomes occur or replay | One notice per committed business event with the correct recipient. |
| A71 S6-LOCALE | Switch English, Russian and Kazakh during discovery | Navigation, filters, currency formats, locale and theme persist while user-entered titles retain their language. |
| A72 S6-UI | Open Review, Notifications, Admin and Analytics in Chromium | Real data, keyboard dialogs, accessible chart alternatives, and no page-level overflow at the four target sizes. |

Use the Release 1 and Sprint 5 fixtures for their 26 browser regressions. Add the Sprint 6 fixture only afterward so the original catalog count remains deterministic. Run all backend tests against PostgreSQL, and keep screenshots and logs from each sprint in its own evidence directory.

## Final release verification

Repeat A01–A72 on PostgreSQL and Chromium, using separate synthetic QA fixtures for the 20-venue pilot and the expanded catalog. Verify 32 KiB proxy rejection, production secure cookies and CSRF origin handling, mock-mode disablement on replay, moderation report limits, and CSV formula and control-leading cells. Verify every booking and ledger race on independent PostgreSQL connections. Rehearse backup and restore into a new isolated database.

Use the Chromium matrix for the rendered 390, 768, 1024 and 1440 px screens. Confirm final screenshots have loaded records and decoded visible images. Run centralized dictionary checks and record native-speaker wording and formal accessibility review as separate activities. [Acceptance criteria](ACCEPTANCE_CHECKLIST.md) · [Timed usability protocol](USABILITY_TEST_PLAN.md)
