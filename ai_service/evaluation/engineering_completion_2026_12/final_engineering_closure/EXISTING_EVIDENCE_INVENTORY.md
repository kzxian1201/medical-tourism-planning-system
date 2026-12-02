# Existing evidence inventory

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | Read-only inspection |


| Package | Content | Status after re-check |
|---|---|---|
| `final_eval_v1/` (1 Dec) | open-licence corpus, GT v1.0, 4-method benchmark, 30 scenarios | unchanged; GT v1.0 hash verified |
| `final_closure_2026_12/` (1 Dec) | AG-11 gate, live free-tier runs (L-A/L-B), signed-out browser E2E | historical; live results remain the only live evidence |
| `engineering_completion_2026_12/` (1 Dec) | GT v1.1, KB retrieval flag, category fix, rag_eval | unchanged |
| `evaluation_cycle_20261202/` (2 Dec) | RKB-PQ v1.0, transition matrix, ADR v1 | 37/38 verify; the 38th (W12 test) changed by IC-1, disclosed |
| `evaluation_cycle_20261202/closure_20261202/` (2 Dec) | IC-1 fix, BM25 readiness, ADR v2 | 34/34 verified at mission start |
| `artifacts/demo/replay-20261128/` | offline replay of demo-mode runs (3 capture files, 6 scenarios) | method current; recaptured here from the current code |

Hypotheses from the mission brief that differ from the repository:
- The replay is `replay-20261128` (not `demo-replay-20261125`, which lives in an older evidence folder).
- The previous IC-2 note "clinic city and accessibility prompt-only" was correct; `DestinationPolicy` and
  `AccessibilityPolicy` exist but no runtime code calls them (verified again).
