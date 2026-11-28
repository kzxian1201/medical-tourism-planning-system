# 08 — Product Acceptance and User Journeys

**Basis:**
- The real production build (`next start`, 127.0.0.1:3100) with the demo-mode backend (`/health`), signed out.
- The replay of real demo-mode backend runs captured today, rendered with the real components.
- The Phase 5 harness evidence (253 checks, 6 widths; synthetic fixtures, no backend).

The signed-in workspace itself (Planning Brief, Concierge, Journey Rail with live data) could **not** be exercised against the real backend (B3, `03`).

The design direction is unchanged: Rain & Paper; a restrained Glass Veil for the Concierge; a paper-like Brief and Final Plan; a calm green-grey canvas. No redesign was done.

## 1. User journeys

A journey that ends in a correct refusal, clarification or safe stop counts as **successful**.

| # | Journey | Evidence | Observed behaviour | Result |
|---|---|---|---|---|
| 1 | Malaysian domestic traveller (e.g. Penang → KL) | Profile field "Budget in US Dollars" (`profile/index.tsx:336`); replay scenario 4 (MYR budget) | A domestic user must enter a **USD** budget. A MYR budget against a USD-priced plan is refused ("does not convert currencies"). The hero copy says "trip **to** Malaysia". Origin-city handling is generic (`test_s6b2b_origin_city.py`). | **PARTIAL**: works only if the budget is entered in USD (`G-P1-03`, `G-P1-04`) |
| 2 | International traveller (Jakarta → KL; demo scenario) | Replay scenario 1 | Request → options → pause → choice → travel → pause → logistics → pause → final plan | **PASS** (replay) |
| 3 | Complete information | Replay scenario 1 | Finalized; budget "incomplete" because the return flight is never priced (D-14, disclosed) | **PASS** |
| 4 | Missing information | DRY L07 (no treatment date); replay scenario 5 (no treatment named) | L07: recovery INCOMPLETE with a remedy. Scenario 5: a clarifying question, 0 model calls. **But** the clarification is drawn inside a full "GoWell MY Itinerary" card ("Status: Not supported", "Print this plan", a "Still to check" list), with the actual question at the bottom. | **PASS** (behaviour) / **UX defect** (`G-P1-05`) |
| 5 | Insufficient budget | Replay scenario 3; DRY L06 | Stops for review; explicit approval; resume | **PASS** |
| 6 | Changing the plan | `test_r3_s1_redo_session.py` (memory); "Regenerate" on each step | Redo marks downstream steps stale | **PASS** (offline) |
| 7 | Rejecting an agent suggestion | Regenerate / redo; an unknown choice is refused | No silent fallback | **PASS** (offline) |
| 8 | Pausing and resuming | Replay scenarios 1 and 6 | Free text doesn't resume; the same choice is still waiting | **PASS** (within one process; lost on restart) |
| 9 | No verified recovery evidence | Replay scenario 2 | INCOMPLETE; the planner estimate is shown as "Planning assistant estimate (not used)"; approving anyway is refused | **PASS** |
| 10 | Can't get reliable information | DRY L08 (not in the KB); KB abstention 10/10 (`05B`) | "No exact entity match"; every UI value carries provenance chips; "Knowledge-base matches cover names only" | **PASS** (retrieval); model behaviour LIVE_ONLY |
| 11 | External service unavailable | `EXTERNAL_TOOLS` stub mode; ZERO-CAP (no model → `failed`, no fabricated plan); "Service mode unknown" banner when the backend is unreachable (observed today) | Fails safe and says so | **PASS** |

## 2. UX and accessibility review

| Area | Observation (today unless stated) | Status |
|---|---|---|
| Navigation | Header with brand, Log in and Create account; mobile menu (inert when closed, per Phase 5); footer with legal links | PASS |
| Information hierarchy | Hero → "How planning works" (7 steps; steps 3, 5 and 6 marked "Waits for your choice") → "A plan that says what it doesn't know" → does/doesn't | PASS |
| Profile editing | Phase 4.1 fixed the float/BFC defect; geometry checks in the harness | Not re-run today |
| Planning Brief / Concierge / HITL | Phase 5 harness evidence only (dialog semantics below 1024 px, focus trap, focus return) | Harness only |
| Error messages | Backend copy for the budget stop and currency now says "start a new plan" (Phase 5 §11.1). `UNRECOGNISED_MESSAGE` says "send your request again", which is correct for that case. | PASS |
| Budget Stop | The UI offers only the Profile page and "Start a new plan" (FE tests `w2_3_budget_stop`) | PASS |
| Final Plan | Paper surface; "Known costs so far (incomplete)"; "Before you rely on this plan"; "not saved to your account"; flight times "as listed … time zone isn't stated" | PASS |
| Refusal rendering | Blocked or unrecognised results reuse the itinerary layout | **Defect** (`G-P1-05`) |
| Mobile and tablet | 390 × 844 and 820 × 1180: **0 px horizontal overflow** on `/`, `/login`, `/register`, `/plan`, `/privacy-policy`, `/terms-of-service` (`artifacts/assessment-20261128/screens/responsive_check_2026-11-28.json`) | PASS (public pages) |
| Keyboard navigation | The first Tab stop is "Skip to main content" on every public route at both widths | PASS (partial check) |
| Focus management, screen reader, contrast, 200% zoom | Phase 5 verified focus rings, dialog semantics and reduced motion **in the harness**. **Not done:** an AccessLint run, contrast measurement, a screen-reader pass, 200% zoom, real-device keyboard. | **NOT VERIFIED** |

**WCAG:** no WCAG 2.2 AA conformance is claimed. The known unverified items above stay open (`G-P1-08`).

## 3. Locked strings and contracts

No UI string, B3-coupled copy (OD-P2-02) or API contract was changed by this assessment.
