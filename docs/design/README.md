# Oyna Premium Hybrid — interactive UI/UX prototype

Open [the historical prototype](index.html) and [design system](DESIGN_SYSTEM.md) to inspect the approved visual direction. The prototype uses fictional in-memory data. It requires no dependencies or network access. If the browser restricts local navigation, run `python -m http.server 8090` from this directory and open http://localhost:8090. The application itself runs at http://localhost:8080.

## Try the prototype

1. Player → Find a pitch → filter → view venue → pick an available slot → confirm reservation → My bookings → cancel. In the review modal you can also simulate a slot conflict, changed price or network failure.
2. Open matches → After-work 5-a-side → join → simulate success (the 10th payment confirms the demonstration match). Try failure or expiry on a different open match.
3. Switch to Owner in the top right → Facilities, Calendar, Matches. Try blocking a free slot, publishing a match or creating a draft facility.
4. Switch to Admin → Owners → approve; Facilities → approve (requires owner approval). Transactions and moderation illustrate later workspace UI.
5. Switch to Guest → sign in/register with fictional input only. Use the half-circle icon to preview light/dark modes. Resize to mobile.

All data, prices, venues, KPIs, credentials, payments and status changes are illustrative, local in-memory UI simulations. Refresh resets the session. The role selector is a design preview, not authorization. There is no server, PostgreSQL, real payment, live calendar, map or real venue photo in this prototype. See the [architecture](../architecture/ARCHITECTURE.md) and [API contract](../api/API_CONTRACT.md) for backend rules. R2 has concept screens and detailed design specifications, not finished functionality.

## Checks performed

JavaScript syntax checked with Node. Chromium Playwright rendered the prototype via injected HTML (browser policy blocked direct file/URL navigation in the work environment). Smoke checks passed for search filter, select slot, confirm private reservation, cancel, tenth mock payment, role switch, owner approval, 390px mobile width and no uncaught JS errors in those flows. This is a prototype smoke check, not the QA acceptance report for the application. Other paths and accessibility still require full testing during development.
