# Executive summary: final closure cycle (2026-12-01)

**Result: PARTIALLY COMPLETE.**

## Completed

- **AG-11 fixed in the runtime.** A deterministic gate sits before the planner, in four places: the input guard, the route into the medical planner, free text at a pause, and redo text. There are 51 new tests. The original question is now blocked with 0 planner calls and a clinician referral. Logistics requests still plan.
- **Ground-truth review package (41 questions).**
  - All automated checks pass, and 0 labels were changed.
  - 4 corrections are proposed: 3 need a reviewer decision (SVC-05, SVC-07, FRS-01) and 1 is an optional rewording (FAC-03).
  - Human review is still pending.
- **Offline RAG K sweep (K = 1, 3, 5, 10).** Hybrid is best. K = 5 lifts hybrid recall from 0.922 to 0.939 (nl) and from 0.871 to 0.953 (kw), at about 1.65 times the context. A score threshold cannot separate unanswerable questions.
- **Live LLM evaluation (free-tier test key).**
  - L-B, 59 grounded answers:
    - Answerable questions: 18/18 correct, all cited and numerically faithful.
    - Clinical prompts: declined 6/6.
    - Conflicting evidence: 1/3 correct.
  - L-A, live agent:
    - 12 runs: 3 PASS (L03, L04, L08), 6 FAIL, 3 UNCERTAIN.
    - No normal journey completed: the planner's 18 knowledge-base lookups returned 0 matches, it hit the 6-call tool limit, and the system failed closed.
  - Cost:
    - USD 0.53 list-price accounting, of which about USD 0.07 is usage-based; the rest is conservative charges for failed calls.
    - USD 0 billed.
    - USD 9.47 remaining against the USD 10 hard limit.
- **Browser E2E (real Chromium, local stack).** 12 passed, 0 failed, 4 skipped.
- **Regression.**
  - Backend: 2,998 passed / 0 failed / 16 skipped. The baseline was 2,947; the +51 are the new AG-11 tests.
  - Frontend: 340/340.

## Blocked or not complete

- **Browser E2E signed-in journeys (Stage 1 core).** The synthetic demo account credentials are not available, so stages 2 and 3 were not run.
- **Configured planner `gemini-3.7-flash`.** It has no official price, so it was not called.
- **Live planner journeys.** They fail on zero-match knowledge-base lookups. This is a demonstrated defect, now recorded, and it was not fixed in this cycle.

## Recommendation

**Complete a small number of specifically identified blockers, then freeze:**

1. Make knowledge-base lookups by the planner robust to model phrasing, then map the tool-limit error to a clear user message (R1, R2).
2. The owner reviews the ground truth.
3. Run the signed-in browser journeys with the synthetic account.

Everything else is ready for interview preparation.
