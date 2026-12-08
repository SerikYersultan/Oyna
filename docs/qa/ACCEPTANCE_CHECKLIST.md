# Oyna 2.0 acceptance checklist

Scope and scenarios follow revised TSIS 5 and 6–7, the approved backlog and QA_PLAN.md. Automated evidence is in [FINAL_AUDIT_REPORT.md](../reports/FINAL_AUDIT_REPORT.md) and [docs/final-audit](../final-audit). Formal team acceptance fields remain open. Use a new QA or demo environment and synthetic data for every acceptance session.

| Backlog | Acceptance task and expected outcome | Verification reference | Team |
| --- | --- | --- | --- |
| US-01 Roles and access | Register, sign in and out as Player. Pending Owner cannot publish and Admin cannot self-register. | A01–A03, Chromium S1 | Pending |
| US-02 Catalog | Browse at least 20 clearly labeled public venues. Unverified or inactive listings remain private. | A04–A05, Chromium S1 | Pending |
| US-03 Filters | Apply city, sport, price, date and availability. Verify URL persistence, clear filters and check empty results. | A06–A07, Chromium S2 and final | Pending |
| US-04 Venue details | Open details, gallery and location. Unknown or hidden venues return a missing state. | A08–A09, Chromium S2 | Pending |
| US-05 Calendar | Inspect an available, booked and blocked interval and navigate dates in Almaty time. | A10–A11, Chromium S2 | Pending |
| US-06 Reserve and cancel | Confirm a free future slot against the server price, then cancel a qualifying reservation. Verify the two-hour boundary and preserved history. | A12–A17, Chromium S3 | Pending |
| US-07 Conflict prevention | Compete for the same interval from independent connections. Verify one booking and claim per trial, exact replay and release/rebooking. | A18–A22, PostgreSQL races | Pending |
| US-08 History | Check only the actor's available booking records and terminal states. Attempt foreign detail and cancellation from a second Player. | A23–A25, Chromium S3–S4 | Pending |
| US-09 Owner scheduling | Approve an owner and venue in order, create a slot and block/unblock it. Reject cross-owner writes. | A26–A28, Chromium S2 | Pending |
| US-10 Publish match | Publish an exclusive 60-minute football match with a valid cutoff and equal KZT price. Confirm zero participants still holds the slot. | A29–A31, Chromium S4 | Pending |
| US-11 Join and leave | Join, replay a join, simulate failure, rejoin and withdraw. Verify ten-place limit and idempotent refunds. | A32–A37, race checks and Chromium S4 | Pending |
| US-12 Confirm and expire | Nine paid places remain open. The tenth confirms the existing claim and one group booking. An incomplete fixture expires and refunds once. | A38–A43, PostgreSQL/Chromium S4 | Pending |
| R2-01 Team and player matching | Set profile privacy, compare recruitment score components, invite/apply and audit membership history. | A44–A49, Chromium S5 | Pending |
| R2-02 Sports and cities | Search Astana padel, verify label and book; confirm football-only open match rules. | A69, Chromium S6 | Pending |
| R2-03 Split payments | Create equal/custom shares, authorize the correct payer, retry payment and cancel the booking to refund. | A50–A54, Chromium S5 | Pending |
| R2-04 Flexible pricing | Compare peak and off-peak rates, reject an ambiguous rule, require checkout reconfirmation after rate edits and retain old snapshots. | A55–A59, Chromium S5 | Pending |
| R2-05 Analytics | Inspect authorized date and facility data, occupancy denominators, CSV security and simulated ledger totals. | A60–A63, Chromium S6 and final | Pending |
| R2-06 Reviews | Verify reviews only for completed reservations, literal text rendering, owner reply and staff moderation. | A64–A65, Chromium S6 and final | Pending |
| R2-07 Notifications | Verify transactional notice, preferences, reminders and private read/unread state. | A66–A67, A70, Chromium S6 | Pending |
| Sprint 6 admin and language | Verify confirmations, suspension, inspection and audit history. Switch EN/RU/KK and both themes on mobile and desktop. | A68, A71–A72 and final | Pending |

## Required demonstrations

Use the separate QA project and environment from [README](../../README.md#final-release-verification). A failure remains open until reproduced and addressed. Session dates, reviewers, decisions, issue links and retest evidence are recorded by the actual participants.

**O2 · Double-booking and exclusive intervals**

```bash
qa exec -T backend python -u manage.py test \
  apps.bookings.tests.BookingConcurrencyTests --verbosity 2
```

Observe the ten A18 trial lines. Each records two independent PostgreSQL connections, one successful reservation, one conflict and one booking/active claim. The additional races cover interleaved blocking and an idempotent retry. To show the recovery screen, run the competing-reservation Chromium scenario in Sprint 3, or select the same slot in two different authorized Player sessions. The database-backed automated trial is the concurrency evidence.

**O3 · Ten-player confirmation and expiry**

```bash
qa exec -T backend python manage.py demo_matches --run
```

Open the printed match routes on the QA origin, substituting port 8081 if the command prints 8080. Verify the group booking as numbered match-player accounts 01 through 10. The incomplete match ends with eight mock refunds and a released claim. For a real local countdown, run `demo_matches --short-cutoff` and watch the worker log. To see the nine-to-ten boundary, run the Sprint 4 acceptance tests that assert the match state before and after the last successful payment.

## Sign-off record

- O1 catalog evidence and O2/O3 booking evidence are attached to the automated audit.
- O4 formal acceptance requires the reviewed critical set, pass/fail dispositions and the timed usability thresholds in the [test plan](USABILITY_TEST_PLAN.md).
- O5 requires actual operator feedback from at least three operators.
- Date, team identities, acceptance decision, unresolved severity, and deployment authorization are unrecorded.
