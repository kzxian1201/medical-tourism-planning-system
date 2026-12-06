# GoWell MY: demo recording checklist (6 December 2026)

Scenario: **`gocare-demo-jakarta-kl-knee-v1`**. Demo mode uses scripted models and synthetic data. A replay is never a live autonomous run, so never present it as one.

This checklist complements the existing `artifacts/demo/GoWell_MY_Demo_Script.md` and `GoWell_MY_Demo_Shot_List.md`. It does not replace them.

> **Demo script §0:** disclosure 3 was updated on 6 December with the current test figures.
> - backend: 3,947 passed / 2 skipped, with disposable PostgreSQL and the real MCP fetch server;
> - frontend: 354 passed (a separate run).
>
> Disclosure 4 still says "keyword lookup". When recording, say instead that the runtime uses BM25 by default, with keyword lookup as an option, and that 0 records are `LIVE_APPROVED` (README §3, "Retrieval").

## 1. Preparation

- [ ] Free RAM is 3 GB or more before starting the backend, frontend and recorder.
- [ ] Start the backend in demo mode with a **non-production** Firebase project id. The command is in demo script §3; no hosted LLM is involved.
- [ ] Frontend: `cd frontend && npm run build && npm run start`. The production build avoids the dev-only "N" indicator that appears in dev screenshots.
- [ ] Use a browser profile with no personal bookmarks or other tabs, at 1440 × 900 or larger, zoom 100%.
- [ ] Use a synthetic test persona only: Jakarta, knee replacement, wheelchair, USD 15,000. No real health data.
- [ ] Turn the OS "reduce motion" setting off for the recording (reveals and ripple are visible). Optionally record one short clip with it on, to show that it is respected.

## 2. Recording sequence

| # | Screen | Do | Expected visible behaviour | Say (accurately) |
|---|---|---|---|---|
| 1 | Homepage, top | Load `/` | The amber **DEMO MODE** banner with the scenario id; ink header; hero headline; the arch labelled **"Illustration · planning steps"**; the glass "You choose at every step" chip. | "A planning workspace, not a booking or medical service. In demo mode everything is synthetic." |
| 2 | How planning works | Scroll slowly | The heading and key stay on the left. Seven steps run down one spine, and solid sage discs mark where the planner waits. | "Three steps wait for a choice, and the budget step may pause. That's enforced on the server." |
| 3 | Example plan, Does / doesn't | Scroll | The "Synthetic demo data" chip; recovery shown as "incomplete"; unknown costs not counted as zero; the "Where it stops" list. | "It says what it doesn't know." |
| 4 | Sign in, profile | Test account → Profile | Profile sections. Pills give a ripple, and a selected pill has a check icon and a halo. Manage account is visible at the bottom. | "The profile seeds the plan. Saving asks for confirmation." |
| 5 | Destructive confirm (optional) | Press "Delete saved profile" then **Cancel** | A glass alert dialog; focus on Cancel. | "Irreversible actions always confirm first." Never confirm on camera with real data. |
| 6 | New plan | Header → New plan | Workspace: Planning Brief, Journey Rail, Concierge. | — |
| 7 | Treatment pause | Send the scripted request; read the cards | Option cards with provenance chips; "Your choice is needed". | "Agent-suggested, labelled with where each detail came from; nothing is system-verified as live data." |
| 8 | Travel and logistics pauses | Choose at each | Unknown prices shown as unknown. | "Choosing is the approval; typing 'yes' isn't." |
| 9 | Final plan | Scroll; open Sources | Incomplete budget, the not-saved note, disclaimers. | "Prices are estimates, not quotes." |
| 10 | Stop behaviour | New plan with the treatment date cleared, **or** budget USD 5,000 | A recovery-incomplete stop, **or** the over-budget review pause. | "It stops and asks; it doesn't guess." |
| 11 | Limits | Back to the homepage, "Where it stops" | — | "Flight search is blocked by provider access. No model is approved for live use. The signed-in journey hasn't been verified end-to-end by an automated test." |

## 3. Known demo limitations (say them, don't hide them)

- Demo mode: scripted models, synthetic hospitals, prices, flights and hotels.
- No model, hosted or local, is approved; `llama3.2:1b` was evaluated and not approved.
- The knowledge base has 0 records approved for live use. MOH Beds data is review-only and excluded from the live knowledge base.
- RapidAPI flight search is BLOCKED (provider permission). The MCP fetch tool is opt-in and off by default.
- Finished plans are not saved to the account. Server sessions use in-memory storage in the demo.
- The signed-in browser E2E is not automated (it needs owner test credentials). If you record steps 4–10 live, that recording is the evidence; describe it as a manual run.

## 4. After recording

- [ ] Note the commit hash and the date in the video description. Record the `main` commit the recording was made from.
- [ ] Sign out, and delete the test user's profile data.
- [ ] Check the video for personal e-mail addresses, bookmarks or notifications before sharing.
