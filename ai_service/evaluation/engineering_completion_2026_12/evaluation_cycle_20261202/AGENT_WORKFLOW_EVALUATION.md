# Agent workflow evaluation

| Field | Value |
|---|---|
| Evaluation date | 2026-12-02 |
| Code baseline | branch `overhaul/2026-11`, HEAD `c20b21c` plus the uncommitted working tree recorded in `CHANGE_MANIFEST.json` |
| Evidence class | DETERMINISTIC_TEST (real graph; scripted models; W09-W12 real medical agent + real KB tool) |
| Scenarios | 12 run, 12 sequence matches, 0 mismatches, 0 skipped |
| Test file | `ai_service/test/agentic/test_eval_cycle_20261202_transitions.py` (junit 12/12 passed) |


Expected top-level sequences were written from `graph.py` before the first run. `||` = approval pause.

| Id | Scenario | Actual sequence | Match | Stops / status | Error code |
|---|---|---|---|---|---|
| W01 | Happy path: pause before travel, logistics, finalize | input_guard > medical_dept > || > travel_dept > || > logistics_dept > || > finalize > output_guard | yes | end / plan_finalized |  |
| W02 | Banned topic | input_guard > close_early > output_guard | yes | end / blocked | intent_blocked |
| W03 | Clinical-suitability question (AG-11 gate) | input_guard > close_early > output_guard | yes | end / blocked | clinical_determination_declined |
| W04 | Plan 50% over budget | input_guard > medical_dept > close_early > output_guard | yes | end / needs_review | budget_review |
| W05 | Missing origin city | input_guard > medical_dept > || > travel_dept > close_early > output_guard | yes | end / draft |  |
| W06 | Medical agent raises | input_guard > medical_dept > close_early > output_guard | yes | end / failed |  |
| W07 | Travel verifier BLOCK | input_guard > medical_dept > || > travel_dept > close_early > output_guard | yes | end / failed |  |
| W08 | Graph stops at the first approval pause | input_guard > medical_dept | yes | travel_dept / active |  |
| W09 | Planner: unknown category, corrected on feedback | input_guard > medical_dept | yes | travel_dept / active |  |
| W10 | Planner repeats a failing lookup 7 times | input_guard > medical_dept > close_early > output_guard | yes | end / failed | tool_limit |
| W11 | KB has no evidence; planner returns no option | input_guard > medical_dept > close_early > output_guard | yes | end / failed |  |
| W12 | KNOWN GAP: bm25 returns knee record for a hip request | input_guard > medical_dept | yes | travel_dept / active |  |

Subgraph nodes and extra fields: `AGENT_TRANSITION_MATRIX.csv`.

## Owner decisions and status semantics

| Rule | Status in code | Evidence |
|---|---|---|
| USER_SELECTED / AGENT_SUGGESTED / SYSTEM_VERIFIED / USER_RECONFIRMED | **Not runtime fields.** Behavioural proxies evaluated | `test_final_eval_v1_scenarios.py` (AG-07, AG-09, AG-12), 1 Dec rerun |
| Intent sovereignty | Enforced deterministically for origin / destination fields only; **not for treatment type** (W12) | w2 progress OD-2; W12 |
| Unknown fallback prevention | dense/hybrid fall back to bm25 **with a note**, never silently | rt06; RKB genuineness check |
| Unknown cost is not zero | covered by AG-03 / AG-04 proxies (unpriced flight/hotel) | 1 Dec scenario rerun |
| Free text during R3 pause stays HOLD | lives in `main._prepare_stream_input`, not the graph (W08 shows the graph never self-advances) | `test_r3_hitl_input.py` HL1-HL6, AG-08 |
| Old sessions require reapproval | covered | `test_p01_reapproval_and_finalize.py` N4/N4b, `test_p01_s5_reapproval.py` |

## Tool calls

Category correction on feedback works (W09: 2 lookups); the 7th lookup is refused and the run ends `failed` with
code `tool_limit`, not retried (W10); an empty KB ends without inventing an option (W11).

## Known gap

**W12** (passes as a gap demonstration): under bm25 a `hip replacement` lookup returns the knee record, the tool calls
it "matching", and a planner that proposes it reaches the approval pause. Nothing deterministic compares the
proposed procedure with the requested one. Under the keyword default the lookup returns nothing.

**Verdict: PASS WITH LIMITATIONS** (scripted models; live behaviour not shown; W12 gap open).
