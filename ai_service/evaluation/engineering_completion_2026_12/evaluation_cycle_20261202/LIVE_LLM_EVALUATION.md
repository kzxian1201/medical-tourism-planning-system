# Live LLM evaluation

| Field | Value |
|---|---|
| Evaluation date | 2026-12-02 |
| Code baseline | branch `overhaul/2026-11`, HEAD `c20b21c` plus the uncommitted working tree recorded in `CHANGE_MANIFEST.json` |
| Evidence class | NOT_EVALUATED in this cycle; HISTORICAL_RECORDED_OUTPUT summarised |
| Live calls this cycle | 0 |
| Reason | explicit owner approval of a new budget is required (directive 2.3); none given |


## Status

No live model call was made. The proposal for approval is `LIVE_BUDGET_PROPOSAL.json` (summary below).
Historical approval (1 Dec, USD 10) is not treated as current approval.

## Proposed budget (NOT approved)

| Item | Value |
|---|---|
| Model | gemini-3.5-flash-lite pinned for planner and verifier (the configured planner gemini-3.7-flash is not on the official pricing page; it is NOT proposed unless the owner supplies a price and approves it) |
| Calls cap | 260 |
| Expected usage cost (list price) | USD 0.422 |
| Worst case (every call fails, charged its guard bound USD 0.0303) | USD 7.89 |
| Proposed hard limit | USD 3.0 (cost guard stops before exceeding) |
| Expected billed | 0.00 if the key is still free tier (to be re-checked); free-tier terms allow provider use of prompts, so only synthetic, non-personal inputs are sent |

Runs: LC-1 planner query provenance: L01, L02, L05, L06, L07, L08, L10 once each under GOWELL_KB_RETRIEVAL=keyword and once under bm25, GOWELL_KB_TRACE=terms (synthetic inputs only) (14 journeys); LC-2 repeat consistency: L01 x3 more under bm25 (3 journeys); LC-3 HITL journey: L06 and L09 resumed through all pauses under bm25 (if LC-1 reaches a pause) (2 journeys).

## Historical live results (1 Dec; same code except the category fix and retrieval flag)

L-B grounded answers (gemini-3.5-flash-lite): 64 sent, 59 OK, 5 failed (all 503);
latency p50 1252.1 ms, p95 6996.5 ms, max 9106.6 ms;
tokens 87576 in / 4939 out; list-price accounting USD 0.317692, billed USD 0.

L-A agent journeys: 12 runs, status {'PASS': 3, 'FAIL': 6, 'UNCERTAIN': 3};
33 model calls, 76436 input / 914 output tokens.
**No live journey completed** (KB category defect).

**Erratum ER-C1.** The 1 Dec report says L-A per-call latency was "NOT MEASURED". The recorded `model_rows` do carry
per-call `ms`. Derived here: 33 calls, model latency p50 1335 ms,
p95 1891 ms, max 2713 ms; input tokens per call p50
2914 (max 3301). These are planner calls only (medical stage).

## Not evaluated

Live consistency of the fixed planner, live tool selection with correct categories, live structured-output rate on
full journeys, live travel / verifier / logistics stages, the configured `gemini-3.7-flash`, LLM-as-judge, human review.
