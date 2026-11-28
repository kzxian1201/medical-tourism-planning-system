# GoWell MY: Demo Shot List

## A. Recorded walkthrough (`recording-20261128/output/GoWell_MY_Portfolio_Walkthrough_20261128.webm`, 5:09)

Scene start times come from `recording_log.json`. Times inside a scene are approximate (±5 s).

| # | Time | Scene (brief §14.2) | On screen | Caption / point |
|---|---|---|---|---|
| 1 | 0:00 | Scene 1: introduction | Title card | What GoWell MY is; what this recording is and isn't |
| 2 | 0:14 | Scene 1: branding and scope | Real homepage; banner "DEMO MODE · synthetic data…" | The banner reads the real backend's `/health`. The product does not book, pay, diagnose or clear. |
| 3 | 0:30 | Scene 2: workspace concept | "How planning works" timeline | Steps 3, 5 and 6 *wait for your choice* (HITL); step 4 may pause for review |
| 4 | 0:50 | Scene 7 (preview) | "A plan that says what it doesn't know" | Unknown costs are never 0; an unchecked recovery is never shown as passed |
| 5 | 1:00 | Scope boundaries | "What GoWell MY does, and doesn't"; footer | The boundaries are stated up front |
| 6 | 1:14 | Identity | Register page; consent checkbox ticked; **nothing submitted** | Firebase Authentication; Terms and Privacy agreement |
| 7 | 1:22 | Ownership boundary | `/plan` signed out, "Log in to start planning" | The backend rejects requests without a token (401) |
| 8 | 1:35 | Privacy | Privacy Policy, "Draft, pending legal review" | The consent claim isn't yet backed (G-P1-06) |
| 9 | 1:46 | Part 2 intro | Replay header disclosure | Real backend runs, scripted models, fictional data |
| 10 | 1:57 | Scenes 3–4: concierge and workflow | Scenario 1, step 1: request → medical options (the "Your choice is needed" pause) | Deterministic intent check; budget-gated options |
| 11 | 2:10 | Scene 5: HITL | Step 2: pick a plan → travel options; trace: recovery PASS **(SYNTHETIC)**, verifier pass → pass | Nothing continues without the user's choice |
| 12 | 2:25 | Scene 4: logistics | Step 3: pick a hotel → logistics options | |
| 13 | 2:35 | Scene 6: final plan | Step 4: final plan, "Known costs so far (incomplete)", "Before you rely on this plan", "not saved to your account", sources | What the plan does and doesn't guarantee |
| 14 | 2:48 | Scene 7: safety | Scenario 2: production registry → recovery INCOMPLETE; approving a flight anyway is refused | The strict recovery rule |
| 15 | 3:19 | Scene 7: budget | Scenario 3: over budget → stop for review → explicit approval → resume | HITL approval is recorded |
| 16 | 3:53 | Scene 7: limitation | Scenario 4: MYR budget vs USD plan → refused | No currency guessing; a domestic-user gap |
| 17 | 4:11 | Scene 7: missing information | Scenario 5: unrecognised request → clarification (0 model calls) | (It is shown inside an itinerary card: G-P1-05) |
| 18 | 4:30 | Scene 5: HITL | Scenario 6: free text at a pause → nothing resumes | |
| 19 | 4:53 | Scene 8: closing | Closing card: capabilities, evidence status, readiness | Offline vs live, stated explicitly |

## B. Owner-run signed-in demo (to record live)

| # | Shot | Action | Must be visible | Must not be visible |
|---|---|---|---|---|
| B1 | Open the app | `http://localhost:3000` | The DEMO MODE banner with the scenario id | Browser bookmarks, other tabs |
| B2 | Sign in | Use the **test** account | The login form (password masked) | The real e-mail address if it is personal. Use a test address. |
| B3 | Profile | Show the trip profile (synthetic persona: Jakarta, knee replacement, wheelchair, USD 15,000, treatment date set) | Saved state | Real health data |
| B4 | New plan | "New plan" → workspace (Planning Brief, Journey Rail, Concierge) | The Planning Brief owned by the user | — |
| B5 | Request | Type "I need a knee replacement in Kuala Lumpur. I use a wheelchair." | Progress status lines | — |
| B6 | Medical pause | Read the option cards (synthetic chips); choose plan 1 | "Your choice is needed" | — |
| B7 | Travel pause | Flights and hotels; N/A prices shown as unknown; choose a hotel | Provenance chips | — |
| B8 | Logistics pause | Choose logistics | — | — |
| B9 | Final plan | Scroll the whole plan; open "Sources" | The incomplete budget, the not-saved note, the disclaimers | — |
| B10 | Safe behaviour | New plan with the treatment date cleared → recovery INCOMPLETE stop; **or** budget USD 5,000 → over-budget review | The stop message and the Profile / "Start a new plan" actions | — |
| B11 | History and refresh | Open History; refresh `/plan` | The plan is not restored (disclosed) | — |
| B12 | Sign out | Header → sign out | — | — |
