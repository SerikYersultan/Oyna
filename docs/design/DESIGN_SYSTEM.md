# OYNA — Premium Hybrid / Design system v1.0

Status: UI/UX design baseline for implementation. The HTML is an offline interactive prototype with fictional venue data and client-only simulated state, not a production application. The source of business rules is `Oyna_Engineering/ARCHITECTURE.md` and `API_CONTRACT.md`, which supersede prototype shortcuts. Reference: revised TSIS 5 and TSIS 6–7, 12 R1 stories / 48 SP, four MVP sprints and two R2 sprints. No new Must commitment is created by this design.

## 1. Brand and art direction

Premium Hybrid combines an editorial dark-green sports landing with a neutral, usable marketplace and an enterprise-style owner/admin workspace. One shared brand, not three different websites. Hero copy: “Find your pitch. Find your people.” Brand signature: `oyna.` with accent dot. Original top-down pitch graphics are temporary design assets; replace venue cards with licensed or owner-provided photos for production, with illustrated fallback if missing. Do not represent reference photos as actual partners. Reference patterns: Turfhub (sports landing), Ngeball (catalog), Amare (reservation), Reservate (calendar), Airbnb (search/results), Playtomic (matches), Linear (workspace), Stripe (financial hierarchy). Use as inspiration, not copied layouts.

## 2. Tokens

| Token | Light | Dark | Purpose |
|---|---|---|---|
| bg | #F5F6F2 | #121A15 | Canvas |
| surface | #FFFFFF | #1C281F | Cards, tables, form surfaces |
| text | #19221B | #EAF0E8 | Main readable text |
| muted | #677368 | #ABB9AB | Secondary text |
| border | #E0E5DD | #35453A | Separation |
| accent | #C8FA45 | #C8FA45 | Primary CTA, selected navigation with dark text |
| forest | #173C29 | #173C29 | Hero/sidebar/secondary CTA with white text |
| soft | #E7EFDC | #2C442D | Subtle tags and selected backgrounds |
| success | #365333 | #CBE4B3 | Status text on appropriate surface |
| warning | #805200 | #805200 on pale amber | Hold/pending |
| danger | #9D3028 | #9D3028 on pale red | Conflict/cancel/failed |

Type: Manrope (preferred, self-host an appropriately licensed font after approval); system sans fallback included in offline prototype. Body 14–16 px, small labels 12–13 px, page heading 34–42 px, hero 45–76 px, numeric values 24–32 px. Use tabular numbers in tables/time/price. Do not use low-contrast lime for normal text on white. Use 4/8 spacing steps, card radius 18, inputs 10, hero 26. Keep shadows subtle; avoid excessive gradients, generic glass cards, neon glows, decorative icons in every label. Distinguish states with text and shape, not color alone. Minimum 44px comfortable mobile targets in final app; visible keyboard focus, semantic headings, labelled fields, reduced-motion support.

## 3. Responsive layout

Desktop 1280–1440: centered max-width 1440, 40px margins, three-column venue cards, split detail with sticky order summary, owner/admin sidebar 220px. Tablet 600–900: two columns, 22px margins, stack booking summary. Mobile <600: 15px margins, single-column cards, compact scrollable navigation, 2-column slots, no page-level horizontal scrolling. Production use accessible bottom navigation or compact menu after testing, sticky booking action only if it does not obscure content. Tables may scroll within their own region. Prefer responsive images and 16:9 crops; gallery supports keyboard and touch.

## 4. Components

- Button: primary lime with dark label, secondary forest/white, outline, quiet link, destructive with explicit label. States: default, hover, focus, disabled, loading; prevent duplicate submission while pending.
- Venue card: photo/fallback, sport/type, sample/verification status (separate), name, city/address, price per hour, details CTA. Never fabricate ratings; show only after R2 verified review data.
- Match card: location, time/date, 5 vs 5, held count, paid count, remaining capacity, per-player price, cutoff. Distinguish pending holds from paid places. Do not label a match confirmed before server says CONFIRMED.
- Calendar: AVAILABLE, BOOKED, OWNER_BLOCK, MATCH_HOLD, PAST; disabled unavailable cells, visible text status, timezone label, price and duration. Selection is not a reservation.
- Form: field label, inline field error, summary error, loading submit, accessible confirmation. Avoid putting validation only in placeholder. Show live quote and ask to reconfirm price changes.
- Feedback: persistent error banner for action failures, transient success toast, skeleton/empty/network-error variants, retry with same idempotency key where applicable. Use aria-live for alerts in actual application.
- Dialog: title, specific outcome, safe cancel, clear primary action; focus containment and restore trigger on close in production. No card fields in mock flow.
- Workspace: role-specific nav, metric cards, calendar matrix, dense readable tables, filters, pagination, and status badges. R2 financial numbers derived from server data, not fixed demo figures.

## 5. Screen inventory and story traceability

| Screen | Route proposal | Release/story | Main UI / action |
|---|---|---|---|
| Home | / | R1 US-02,10 | Search, popular sample venues, open matches, owner CTA |
| Catalog | /facilities | R1 US-02,03 | Search, city/sport/max price, pagination, no-results |
| Facility detail | /facilities/:id | R1 US-04,05 | Gallery, description, address, date/slot grid |
| Login / register | /login, /register | R1 US-01 | Separate register/login; player or pending owner; no admin signup |
| Profile | /profile | R1 session summary; R2 editable profile | Identity, role, logout; optional preference edits in R2 |
| Reservation review | /facilities/:id/reserve | R1 US-06,07 | Date/time/duration/price, confirm, handle conflict or price change |
| My bookings | /bookings | R1 US-08,06 | Upcoming/history/cancelled; own private and eligible group bookings |
| Matches | /matches | R1 US-10,11 | City/date filters, capacity and cutoff, per-person price |
| Match detail | /matches/:id | R1 US-11,12 | Held/paid count, join/leave, confirm or expire state |
| Mock checkout | /matches/:id/payment | R1 US-12 | Explicit mock banner, amount, success/failure simulation, no card fields |
| Owner workspace | /owner | R1 US-09; analytics R2 | Operational overview, pending approval state; analytics gated |
| Owner facilities | /owner/facilities | R1 US-09 | Own venues, draft creation, edit, submit for review |
| Owner schedule | /owner/calendar | R1 US-09,05,07 | Create/edit slot, manual block, release own block, conflict response |
| Owner bookings | /owner/bookings | R1 US-09 | Filter own venue bookings, read-only protected claims |
| Owner matches | /owner/matches | R1 US-10 | Publish on a free slot, total price divisible by 10, cutoff before start |
| Admin owners / venues | /admin/owners, /admin/facilities | R1 US-09 | Approval/rejection queues, reason, owner approval before venue approval |
| Teams / players | /community | R2 | Search skill, sport, city and availability; invite or apply |
| Pricing | /owner/pricing | R2 | Effective date/time bands, peak/off-peak rules, price preview; existing quotes preserved |
| Analytics | /owner/analytics | R2 | Date/venue filters; occupancy, recovered slots, revenue and commission |
| Reviews | /facilities/:id/reviews | R2 | Verified completed booking eligibility, report/moderation |
| Notifications | /notifications | R2 | Read/unread, event links, preferences |
| Transactions/moderation | /admin/transactions, /admin/moderation | R2 enhanced admin | Mock ledger read view, reports and reasoned decisions; no real payouts |
| Map view | /facilities?view=map | R2 optional candidate | Real authorized coordinates/provider only, accessible list fallback; no invented map pins |
| Error states | all | R1/R2 | 401/403, 404, 409, 429, 5xx, empty/loading and offline |

The prototype demonstrates selected R1 screens and lightweight R2 concept views; it does not implement every route or server-side rule. Full map, translations, real pictures, production accessibility and R2 functionality are implementation work.

## 6. Core flow acceptance for design

**Private booking:** browse > filter > detail > date > available slot > review > server confirmation > My bookings. At 409 SLOT_CONFLICT clear selection and refetch availability, never show a success state. At PRICE_CHANGED render fresh quote and require explicit confirmation. Cancellation at exactly 2 hours before start allowed; later disabled with reason based on server `can_cancel`. R1 private reservation does not require online payment.

**Open match:** browse > match detail > join (pending place) > mock checkout > successful payment > show paid/held separately. Only 10 active paid participants before cutoff create a group booking. Failed payment releases pending place. Incomplete match expires and refunds simulated paid amounts once. Repeated event does not create duplicate UI entries. Group booking cannot be cancelled as private. Use server times, not browser countdown as final authority.

**Owner:** pending account can save draft but cannot publish a schedule or match. Approved owner + approved venue can manage slots, block free intervals, publish 60-minute match with total divisible by 10. Show clear conflict instead of silently overwriting. Existing reservations stay visible even if listing hidden. Review status changes require actual API.

**Admin:** authorized role only. Review owner and venue separately; reason on rejection, explicit confirmation. No trust in client role selector in final application. Use object-level checks. R2 moderation stays separate from R1 approval.

## 7. Handoff to implementation

- Preserve `index.html` as reference only; implement React + TypeScript components instead of copying its global state and inline onclick handlers. `frontend/src/shared/ui`, `features/{auth,facilities,bookings,matches,owner,admin}`.
- Connect shared API client to `/api/v1/` using sessions/CSRF and contract error codes. Use URL query filters and server timezone Asia/Almaty. Use integer KZT and server snapshots.
- Implement English first (matches coursework), then Russian/Kazakh translations with local format and font glyph verification; no fake translation toggle. Desktop and mobile QA at 390, 768, 1024, 1440 px; keyboard navigation and contrast check.
- For development use fictional sample accounts and venues. Replace fallback pitch art with verified/licensed photos and alt text; if photo missing, use fallback. Never claim a demo listing is a real partner.
- For R2 retain the full roadmap: team/player matching, refined split payment, flexible pricing, analytics, reviews, notifications, additional sports/cities and enhanced moderation. Estimate stories and capacity before committing. Real payment remains outside R1.
