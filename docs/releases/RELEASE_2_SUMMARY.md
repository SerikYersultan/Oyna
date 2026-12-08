# Oyna 2.0 | Release 2 implementation summary

Release 1 delivered US-01–US-12 for the Almaty football pilot. Release 2 extends those same accounts, venue records, schedules and exclusion constraints. The Jira CSV retains the original planning snapshot, including unestimated candidates. Sprint 5 and Sprint 6 report engineering estimates and execution evidence separately.

| Backlog item | Implementation | TSIS objective relationship |
|---|---|---|
| R2-01 Team and player matching | Sprint 5 profiles and recruitment with score explanations, invitations, applications and membership history. | Extends player discovery beyond venue search while preserving privacy. |
| R2-02 Additional sports and cities | Sprint 6 expands to football, basketball, volleyball, tennis, padel and badminton across Almaty, Astana and Shymkent. | Extends O1's catalog, search and venue detail workflows. The O2 reservation conflict rules and O3 football policy still apply. |
| R2-03 Split-payment refinements | Sprint 5 adds mock equal or custom KZT shares for private reservations, with idempotent refunds on eligible cancellation. | Extends O2 private reservations and O3 simulated financial controls. |
| R2-04 Flexible pricing | Sprint 5 adds owner tariffs, previews, immutable totals and explicit checkout reconfirmation. | Extends O1 owner operation and O2 pricing integrity. |
| R2-05 Owner business analytics | Sprint 6 adds scoped reservation, capacity and mock ledger reporting, heatmaps, comparisons and CSV. | Gives owners instrumentation for the utilization questions in O5. Real operator feedback remains a separate activity. |
| R2-06 Reviews and ratings | Sprint 6 adds verified booking reviews, owner replies, reports and staff moderation. | Adds marketplace trust to O1 and extends O4 role and eligibility coverage. |
| R2-07 Notifications | Sprint 6 adds inbox, preferences, event notices and upcoming reservation reminders. | Supports O2 and O3 follow-through after booking, payment, cancellation and expiry. |
| S6-ADMIN and S6-LOCALE | Admin control and audit tools, plus English/Russian/Kazakh and responsive polish. Local tracking IDs for the approved prototype and sprint brief. | Extends O4 engineering coverage and supports later usability sessions. |

## Evidence and acceptance

O1–O3 have engineering evidence in the [Sprint 2](../reports/SPRINT_2_REPORT.md), [Sprint 3](../reports/SPRINT_3_REPORT.md) and [Sprint 4](../reports/SPRINT_4_REPORT.md) reports. The [Sprint 5](../reports/SPRINT_5_REPORT.md) and [Sprint 6](../reports/SPRINT_6_REPORT.md) reports contain the Release 2 implementation and regression evidence. O4's scripted checks are distinct from its timed user and owner tasks. O5 requires real operator feedback. Formal project acceptance and external deployment are still pending.

The [README](../../README.md) describes the local demonstration. [Architecture](../architecture/ARCHITECTURE.md), [API](../api/API_CONTRACT.md) and [QA](../qa/QA_PLAN.md) track implementation decisions and reproducible checks. The source objectives are in the [revised Charter](../academic/Oyna_TSIS_5_Revised.pdf) and [revised backlog and planning document](../academic/Oyna_TSIS_6_7_Revised.pdf).
