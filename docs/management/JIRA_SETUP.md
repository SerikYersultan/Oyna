# Oyna 2.0 | Jira setup and evidence guide
Group 34 · PjM 101 · revised baseline, 1 December 2026

## 1. Import
Create an empty company-managed Scrum software project/space, name Oyna, key OYNA (if available). Enable Epic, Story and Sub-task types, time tracking and Story Points. Invite the five team members. Set estimation to Story Points. All 77 items are planned, not completed. Do not import again if the first import succeeds.

As a Jira administrator, use Settings > System > External system import > CSV (switch to the older import experience if the wizard requires it). Select JIRA_IMPORT.csv and the new project. The ordinary bulk-create CSV importer does not preserve multilevel hierarchy. Map Issue ID to Issue ID/Work item ID, Parent to Parent, Issue Type to Issue Type/Work type, Summary to Summary, Description to Description, Status to Status, Priority to Priority, Labels to Labels, Story Points to Story Points, Original Estimate to Original Estimate. Estimates are Jira duration strings (e.g. 7h); if your importer requires seconds instead, leave that column unmapped and enter the estimates manually. Verify field mapping and preview before import; only map fields your Jira instance exposes. Map Epic, Story and Sub-task to existing issue types. Map To Do to the initial status. Map Medium/High to the corresponding priorities. Parent rows precede their children; numeric IDs are import references, not Jira issue keys. If Parent is missing, enable subtasks and check the field configuration/screens; consult the official hierarchy guide. Do not substitute Epic Link blindly. After import confirm that a sample epic contains its stories and that each story contains its subtasks. If needed, add missing parent links manually. Do not reimport the entire file to repair individual failures.

Official Atlassian docs (checked for current import guidance):
- https://support.atlassian.com/jira-software-cloud/docs/import-data-to-a-software-project-using-a-csv-file/
- https://support.atlassian.com/jira/kb/keep-issue-parent-child-mapping-during-csv-import-to-jira-cloud/
- https://support.atlassian.com/jira-software-cloud/docs/use-your-scrum-backlog/

ASSIGNMENTS.csv gives proposed assignees. Match actual Jira accounts manually; no email/account IDs are guessed. Do not import this reference CSV as additional issues. Use real Jira keys after import.

## 2. Board and release setup
Suggested workflow: To Do -> In Progress -> In Review -> QA -> Done. Create or map statuses/columns using project permissions. Blocked is a flag, not Done. Return failed QA to In Progress with a bug link. Done requires a reviewed PR, integrated UI/API, passing relevant GWT and documented QA evidence, plus review/demo acceptance. Use Story Points only on Stories, hours only on subtasks; do not sum the two units or award partial SP. All imported items start To Do.

Create versions R1 - MVP and R2 - Extended Platform; set Fix Version on stories in the corresponding release. Create six sprints in backlog (two weeks each), assign R1 stories by labels sprint-1 through sprint-4; subtasks inherit their parent sprint or follow Jira configuration. Do not put epics into sprints. R2 candidates have label release-2 and remain unscheduled until refinement/estimation. Drag stories to match TSIS 6–7 rank (US-01, 02, 04, 03, 09, 05, 06, 07, 08, 10, 11, 12). Add Blocks links according to Dependencies in story descriptions where applicable; co-deliver US-06/07 rather than accepting an unsafe reservation slice. The CSV imports hierarchy but does not claim to create actual sprints, fix versions, workflow configuration, accounts or links.

| Sprint | Relative weeks | Stories | Planned SP | Goal |
|---|---|---|---:|---|
| 1 | 1–2 | US-01, US-02 | 8 | Secure role-aware account and seeded catalog vertical slice |
| 2 | 3–4 | US-04, US-03, US-09, US-05 | 14 | Search, venue details, owner availability |
| 3 | 5–6 | US-06, US-07, US-08 | 11 | Private reservation, cancellation, history, 10 concurrency trials |
| 4 | 7–8 | US-10, US-11, US-12 | 15 | Open matches, mock settlement, expiry, MVP acceptance |
| 5–6 | 9–12 | R2 candidates after grooming | TBD | Community, pricing, analytics, reviews, notifications, expansion |

Original deadlines are course reference dates only. Choose actual sprint start/end dates at restart and record sponsor approval; do not backdate worklogs, test outcomes or completed sprints. Use two-week durations. Start Sprint 1 only after actual planning; leave future sprints inactive. The 12 R1 story estimates total 48 SP (28 existing Must + 20 proposed extensions); 12 SP/sprint is the planned mean, not observed velocity. No SP allocated to epics/subtasks/R2. S2–4 task-level hours require planning. MVP 320h includes 288 scheduled + 32 reserve. Each sprint 80h capacity; S1 72h scheduled + 8h reserve. Reserve is inside the cap, not additional work. R2 up to 160h only if approved.

## 3. Sprint 1 planning checklist
- Confirm US-09–12 scope and sponsor approval; verify the revised start and demo date.
- Hold actual grooming and planning poker, record vote/decision evidence and revise estimates consistently if needed.
- Confirm tasks and owner accounts against ASSIGNMENTS.csv, review the API and UI contracts.
- Capacity: PM 15+1h, UX 15+1h, FE 14+2h, BE 14+2h, QA 14+2h (planned + reserve).
- Select only US-01/02 and their subtasks. Start sprint with agreed goal and actual dates.
- Track remaining estimates and actual worklogs; log defects with reproduction, expected vs observed, severity, build, story link.
- Daily Scrum: what moved toward goal, next work, impediments; record actual decisions. Sprint review: demonstrate working vertical slice, record accepted SP and carry-over. Retro: collect actual Start/Stop/Continue, emotion ratings and action owners.

## 4. Evidence for instructor
Use Backlog/Board, sprint report, burndown, velocity and version/release views after actual activity. Jira chart availability varies by plan/configuration. Record worklogs against tasks; do not present elapsed time as effort. Record accepted story points only when Done, and carry incomplete items into next planning. Keep planned-vs-actual distinct. Burnup: cumulative accepted SP vs approved scope; if scope changes, show revised total and date. Burndown: remaining planned SP across sprint; do not fabricate actual line. For QA use QA_PLAN.md (43 planned core checks plus regression) and evidence template. Show PRs, tests, source code, app demo and Jira links together.

Example JQL (replace OYNA with actual key):
- `project = OYNA ORDER BY Rank ASC`
- `project = OYNA AND labels = "sprint-1" AND issuetype = Story`
- `project = OYNA AND sprint in openSprints() AND statusCategory != Done`
- `project = OYNA AND issuetype = Bug AND statusCategory != Done`

## 5. Release gate
O1: S2 catalog with >=20 labeled sample venues, owner availability. O2: S3 private booking/cancel/history plus 10 real concurrency trials. O3: S4 match publish/join/expiry/confirmation, capacity invariants. O4: all critical checks pass, >=90% of >=30 executed tests; 4/5 players within 5 minutes, owner usability target as Charter. O5: seek feedback from >=3 actual facility operators; report real responses. Record actual evidence, not planned values as results. Commercial investment remains separate from the $0 academic cash budget.
