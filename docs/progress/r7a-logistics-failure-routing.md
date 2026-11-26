# R7a — A failed logistics step is never offered for approval

Part of Week 2 (branch `overhaul/2026-11`). Base: `045948d`. Not committed: the change is in the working
tree on top of `045948d`, together with the earlier uncommitted P01, S6-B0, S6-B1 and S6-B2 work.

**Status: IMPLEMENTED — OWNER REVIEW REQUIRED** (2026-11-14, updated the same day for OD-3; see
"Update: OD-3 empty-result handling" below). Not accepted.

## Requirement
The W2-0/R1 audit gap E7, recorded before the fix as a strict xfail:
`test_w2_audit_gaps.py::test_failed_logistics_is_not_offered_for_approval`
("logistics_dept -> finalize is unconditional, so a failed logistics step still asks for approval").
In `GoCare — Week 2 Project Status` (2026-11-10), R7 is "define the final plan's status and finalize
conditions; handle logistics failure", depending on R2 and R6. This record covers only the
logistics-failure routing (here: R7a). The finalize conditions that depend on R6 (here: R7b) are not
started.

## Change
`ai_service/src/agentic/graph/graph.py`, `route_after_logistics`: a stopped workflow (`is_stopped`:
ERROR or BLOCKED) goes to `close_early`, before the unchanged verification binding (`is_pass_for`).
It mirrors `route_after_travel`. `close_early` builds the existing FAILED proposal (`_failed_proposal`)
with the logistics error as its reason.

Unchanged: the logistics node (it already records `Logistics planning failed: …` as a recoverable
error), the logistics entry check, `is_pass_for`, the S5 finalize guard, `close_early`/finalize logic,
the skipped-logistics path (no needs recorded → still pauses before finalize), the API and the frontend.

## Tests
- `test_w2_audit_gaps.py::test_failed_logistics_is_not_offered_for_approval`: strict-xfail marker removed
  in the same change (assertions unchanged). Before the change, run with `--runxfail`, it failed with
  `assert ('finalize',) != ('finalize',)`.
- `test_r7a_logistics_routing.py` (new, 7 tests):
  - R7a-1: failed logistics → `close_early`, nothing left to approve, proposal FAILED (never
    PLAN_FINALIZED), and the reason carries the logistics error.
  - R7a-2: that FAILED proposal has the generic next step, not a medical recovery message (S6-B1
    review F4 path, now reachable: `medical_recovery_note` returns None for a passing recovery check).
  - R7a-3 (control): successful logistics still pauses before finalize.
  - R7a-4 (control): skipped logistics still pauses before finalize.
  - R7a-5: routing unit — ERROR and BLOCKED go to `close_early` even when `is_pass_for` would allow
    finalize; ACTIVE with an accepted PASS goes to finalize.
- Mutation check (scratch only, file restored and hash-verified): without the routing change, 5 of the
  8 tests fail; the 3 controls pass.

## Test evidence (2026-11-14, Windows, `.venv` Python 3.11)
Environment: all provider keys set to `dummy`, `POSTGRES_URI` and `GOCARE_TEST_POSTGRES_URI` empty,
`GOCARE_RUN_REPORTS=0`, tracing off. No model, Firebase or database call was made.

| Command (repository root) | Result | Exit |
|---|---|---|
| `python -m pytest -q` before any change (baseline) | 1082 passed, 9 skipped, 8 xfailed, 0 XPASS | 0 |
| `python -m pytest -q test_r7a_logistics_routing.py` + the E7 test | 8 passed | 0 |
| `python -m pytest -q -rxX` after the change | 1090 passed, 9 skipped, 7 xfailed, 0 XPASS | 0 |
| `python scripts/gen_frontend_types.py --check` | in sync | 0 |
| `git diff --check` | clean | 0 |

1090 = 1082 + 7 new + the former R7 xfail. The 7 remaining xfails are W2-3 (5) and R5 (2), unchanged.
Frontend tests and `tsc` were not run: no frontend, schema or generated-contract file changed.

## Limits
- Retrying logistics, and what an empty or partial logistics result means for the final plan, are not
  specified (R7b / L-series).
- A FAILED proposal after a verified travel step discards the approved medical and travel choices from
  the user's point of view (they must start again). Whether a recoverable logistics failure should
  instead offer a retry is an owner decision for R7b.
- Real logistics provider behaviour is not tested (scripted agent only).
- Review 2026-11-14 (v2 report §6.1) found that logistics that was needed but returned no structured
  result without raising was recorded as ACTIVE and offered for approval (gap R7a-6). Closed by OD-3,
  below.

## Update: OD-3 empty-result handling (2026-11-14)
Owner decision OD-3: required logistics with no usable result must never be treated as a success.

Change in `logistics_subgraph.py`: `unusable_logistics_result()` names why a result cannot be used:
- none;
- not a `TravelLogisticsOutput` (or a dict that does not validate);
- `status` other than SUCCESS;
- `error` set;
- no content in any of the six content fields.

The attempt node then records a terminal failure, `Logistics planning failed: <reason>`, through the
existing `update_workflow(error=…)` contract (status ERROR). The unchanged `route_after_logistics` sends
it to `close_early`, which builds a FAILED proposal. No new status was added.

What stays the same:
- A step that is not required (no dietary or accessibility needs, no immediate context) is still
  skipped, still pauses before finalize, and no attempt is counted.
- A usable plan is stored as `TravelLogisticsOutput` and pauses before finalize.
- An empty result is deterministic (missing evidence), so it is never retried (OD-4,
  `w2-retry-budget-od4.md`).

Tests:
- The `test_R7a_6_…` strict-xfail marker came off with the fix.
- New `test_od3_logistics_result.py`, 21 tests:
  - the unusable shapes (7) and usable shapes (3);
  - through the graph, each unusable shape ending FAILED at `close_early`: 1 call, nothing to
    approve, no stored plan, ledger `failed` (7);
  - an exception (1);
  - a skipped step (1);
  - a valid plan (1);
  - the travel verdict with a passing recovery check still `is_pass_for` the pair, while the plan fails
    on logistics alone (1).

Fixture updates:
- `test_graph_flow.py` now uses `usable_logistics()` as the default logistics fixture. The old
  `TravelLogisticsOutput()` is empty, which is now a failure.
- `test_r3_hitl_input.py::test_O1_…` uses a usable plan that still has no selectable option, so its
  check (nothing to approve at finalize) is unchanged.

Mutation (scratch only, restored): `unusable_logistics_result` always None → 17 of 73 failed in the
OD-3, OD-4 and R7a files.

Exact hunks (against the pre-run copies): `logistics_subgraph.py` 4 hunks (+73/−14, shared with OD-4);
`test_r7a_logistics_routing.py` 1 hunk (marker removed); `test_graph_flow.py` 1 hunk;
`test_r3_hitl_input.py` 1 hunk.
