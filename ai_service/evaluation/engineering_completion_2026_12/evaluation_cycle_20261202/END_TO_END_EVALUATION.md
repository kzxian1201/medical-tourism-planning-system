# End-to-end evaluation

| Field | Value |
|---|---|
| Evaluation date | 2026-12-02 |
| Code baseline | branch `overhaul/2026-11`, HEAD `c20b21c` plus the uncommitted working tree recorded in `CHANGE_MANIFEST.json` |
| Evidence class | HISTORICAL_RECORDED_OUTPUT + DETERMINISTIC_TEST; no new browser run |
| New E2E runs this cycle | 0 |


## Status

No new browser or live end-to-end run was possible offline. The latest evidence is the 1 Dec engineering-completion
run: 12 passed, 0 failed, 4 skipped (signed-in journeys need `GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD`).

| Area | Evidence | Verdict |
|---|---|---|
| Authentication (Firebase), signed-out gate | 8 signed-out browser tests (1 Dec); auth API tests in the backend suite | PASS WITH LIMITATIONS |
| Session creation, chat, SSE, pause/resume over HTTP | backend API tests (`test_e5a_workflow.py`, `test_r3_hitl_input.py` HL4-HL5), demo journey B3 | PASS WITH LIMITATIONS (demo mode) |
| Signed-in journey in a browser | none | **BLOCKED** |
| Live planning journey | none completed (1 Dec) | NOT EVALUATED |
| Session isolation | SYS-08 (memory registry, one process) | PASS WITH LIMITATIONS |
| State persistence | memory only; Postgres start refused (P1-N1) | LIMITATION |
| Time to first response / token cost per journey | not measurable without a live journey | NOT EVALUATED |

## Blocked tests

| Test | Prerequisite |
|---|---|
| 4 signed-in browser journeys (`e2e/test_final_closure_signed_out.py` skips + B3 signed-in) | a synthetic Firebase test account in `GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD` |
| Live E2E journey | budget approval (`LIVE_BUDGET_PROPOSAL.json`) + the above |
| Postgres persistence | owner decision on P1-N1 |

**Verdict: End-to-End BLOCKED** (signed-in); signed-out/demo PASS WITH LIMITATIONS.
