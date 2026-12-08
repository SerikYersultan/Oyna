# Oyna 2.0 timed usability protocol

This protocol is ready for moderation. Participant recruitment, testing, interviews and observations are pending. Use only a separate synthetic QA stack. Ask permission before collecting feedback or recording the screen. Use participant IDs P01–P05 and O01–O03, allow participants to stop at any time and record no passwords or payment details.

## Setup

- Recruit five players and three people to complete the owner-role scenario. Identify facility operator status separately. Use at least one mobile and one desktop viewport. Record device, input method, language and accessibility needs only as volunteered.
- Prepare signed-in Player sessions with unique mock accounts and a distinct free synthetic slot per participant. Prepare each approved Owner session with its own approved facility, a free football slot and a valid cutoff window. Restore the isolated fixture between sessions or allocate separate test records.
- Show the home page for Player tasks and the Oyna Business overview for Owner tasks. Ask participants to think aloud. Read the task prompt exactly, start the clock as specified and avoid naming controls or routes. Log the time and content of any hint. Offer help after the timebox and record the outcome as assisted.
- After the timed task, ask the participant to rate ease from 1 to 5 and describe where they hesitated. Record observed behavior and verbatim remarks with consent. Keep notes outside the repository until sanitized.

| Task | Participant prompt | Start and stop | Success criterion |
| --- | --- | --- | --- |
| P1 Discover and reserve, 5 min | Find the assigned sport and city for the stated date, choose the indicated hour and reserve it. Tell me when you believe the reservation is confirmed. | Start after prompt with home visible. Stop at correct confirmation or 5 minutes. | Correct synthetic venue/slot and confirmed reservation, unaided, within five minutes. Target at least 4 of 5. |
| P2 Find, cancel and confirm release, 3 min | Find the reservation you made, cancel it and tell me what changed. | Start after P1 or give a separate existing booking. Stop when cancelled status is shown or at 3 minutes. | Correct reservation cancelled, confirmation understood. Record secondary observations separately. |
| P3 Interpret mock match and review, 3 min | Find a football match, explain the places and the payment notice, then explain who can review a venue. | Start with home after P2. Stop after correct interpretation or at 3 minutes. | Interprets available places and identifies simulated payment and completed-reservation eligibility. |
| O1 Schedule, publish and inspect, 8 min | Publish the specified one-hour slot, make it a ten-place football match, then check its current status and held places. | Start after prompt with Business overview visible. Stop at the correct published OPEN match/status or at 8 minutes. | Correct slot and match published, zero-held status identified without prompting. Target at least 2 of 3 owners. |
| O2 Interpret analytics, 4 min | Choose your assigned venue and date range. Explain what occupancy and mock payment volume represent, then find the CSV. | Start after O1 and stop when the participant explains the data and locates the export or reaches 4 minutes. | Understands retained schedule denominator and simulated amounts. Record concerns separately. |

For every task record participant ID, start/stop, duration, completion (unaided / assisted / failed), hints, navigation or validation errors, and exact environment. Report denominators and incomplete tasks. Do not substitute internal automated results for these observations.

## Facility operator feedback

Invite at least three actual facility operators. Ask about operations and feasibility using fictional examples. Record facility type and general workflow, along with permission to quote.

1. How do customers currently find an available slot and confirm or cancel it?
2. How often do you have unused peak and off-peak time? Do you keep published schedules, blocked times and actual attendance data separately?
3. Would you consider publishing an open football match for an unused slot? What would need to be true about scheduling, cancellation and participant attendance?
4. What is your reaction to a two-hour cancellation policy? What exceptions would you need to handle?
5. What safeguards or reports would you need before using an online marketplace? Ask about privacy, refunds, dispute handling and owner verification.
6. Which sports, locations, languages and price rules would make this useful for your facility? What is missing?
7. On a 1–5 scale, how willing would you be to try a limited pilot? What is your main reason and most important objection?

Log response, follow-up and consent per participant. Summarize themes and objections only after actual interviews. Do not infer revenue changes or attendance from mock activity.
