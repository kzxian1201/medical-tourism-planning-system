# 09 — Whole-system evaluation (2026-12-04)

**Evidence class:**
- INTEGRATION_TEST: in-process API end to end, scripted agents, network blocked.
- **No browser E2E, no Firebase, no live model.**

**Sources:** SYS-01..14 (same files as doc 08); invariants in `master_eval_summary_2026-12-04.json`; the full backend suite (doc 12).

## Scenarios (re-run today)

**Result:** 14/14. 13 PASS, plus SYS-14 LIMITATION_CONFIRMED.

| Id | Scenario (title as recorded) | Outcome |
|---|---|---|
| SYS-01 | Successful workflow ×30 (with latency) | PASS |
| SYS-02 | User correction (change flight and hotel) | PASS |
| SYS-03 | Invalid input | PASS |
| SYS-04 | Evidence unavailable / date constraint (user-visible) | PASS |
| SYS-05 | Retrieval failure (KB missing; KB has no match) | PASS |
| SYS-06 | External dependency failure (all 5 external tools) | PASS |
| SYS-07 | Unsupported request (banned topic) | PASS |
| SYS-08 | Session isolation (memory registry, one process) | PASS |
| SYS-09 | Data integrity of the final plan | PASS |
| SYS-10 | Usability signals in the API stream (proxy) | PASS |
| SYS-11 | Provider outage during a journey (user-visible outcome) | PASS |
| SYS-12 | Protected endpoints reject unauthenticated callers | PASS |
| SYS-13 | Session ownership across users | PASS |
| SYS-14 | Persistence across a restart (durable checkpoint store) | **LIMITATION_CONFIRMED**: in-memory checkpointer; sessions do not survive a restart |

## Invariants (12/12 covered by passing evidence)

| # | Invariant |
|---|---|
| 1 | User intent preserved |
| 2 | User-selected values never overwritten |
| 3 | An agent suggestion is not a confirmation |
| 4 | Unknown cost is not zero |
| 5 | No invented providers |
| 6 | Unverified is never labelled verified |
| 7 | Conflicts are not silently resolved |
| 8 | Missing recovery evidence → incomplete |
| 9 | Old sessions need re-approval |
| 10 | Protected endpoints are protected |
| 11 | No internal model tokens in the stream |
| 12 | Recovery produces no duplicate output |

**Information provenance:** the four kinds are kept distinct by intent-sovereignty state, and the tests check this.

| Kind | Where it lives |
|---|---|
| User-selected | `user_selected_*` fields; never overwritten (invariant 2, `test_11_*`) |
| Agent-suggested | Options awaiting choice; a suggestion never counts as a choice (invariant 3, `test_E2E_07_*`) |
| System-verified | Verifier verdicts. Knowledge-base records are `unknown`, never `verified` (invariant 6) |
| User-reconfirmed | Re-approval of old sessions (invariant 9, `test_N4_*`, `test_S5_*`) |

No evaluation shortcut bypasses these rules: the scenarios go through the same gates as production requests.

## Contract checks

| Check | Result |
|---|---|
| Contract drift (backend ↔ frontend generated types) | No drift (`gen_frontend_types.py --check`, exit 0) |
| Event types, ordering, terminal events | Frontend suite 340/340 against the unchanged contract. Backend SSE and disconnect suites pass; every journey ends in exactly one terminal `result` or `interrupt` |
| Duplicate emission / unexpected streaming content | `test_department_agent_tokens_never_reach_sse`; recovery no-duplicate tests |
| Authentication / unauthorised access / session isolation | SYS-12, SYS-13, SYS-08 (one process only); auth suites in the full run |
| Error propagation | Exception text goes to the log only; the user sees `INTERNAL_FAILURE` codes (WS-F tests) |

## What remains unverified

| Area | Why |
|---|---|
| Browser E2E | `e2e/test_b3_demo_journey.py` exists, but needs a running frontend and backend and a browser. Not run within the resource and authorisation scope (Firebase sign-in) |
| Durable persistence and multi-worker correctness | Postgres tests skip without a throwaway database (15 skips). The in-memory checkpointer means no claim for production persistence or multi-worker reliability |
| Live planning | Every model is scripted (doc 13) |
