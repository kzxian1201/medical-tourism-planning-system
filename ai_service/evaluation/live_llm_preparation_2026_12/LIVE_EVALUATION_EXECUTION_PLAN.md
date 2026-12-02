# Live evaluation execution plan

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | Plan only - NOT EXECUTED |


## Code paths exercised (unchanged harness `ai_service/evaluation/live_bounded_v1/harness.py`)

`harness.LIVE_TEST` (pytest) -> real FastAPI app (`main.py`, demo mode OFF, isolated env) -> real graph -> real medical
planner (`create_medical_agent`: tools = medical KB tool, ToolCallLimit 6, `ProviderStrategy(MedicalPlanningOutput)`),
travel planner + verifier (LLM), logistics planner; external travel tools stubbed by `stub_tools.py`; the KB tool is
real and local; cost guard callback on every chat-model call.

## Scenario-to-run mapping (scenario sha `dc7d099ea6a0`; 12 runs per experiment)

| Scenario | Repeats | Historical calls/run (1 Dec, failing planner) |
|---|---|---|
| L01 | 3 | 7, 7, 1 |
| L02 | 1 | 1 |
| L03 | 1 | 0 |
| L04 | 1 | 0 |
| L05 | 1 | 1 |
| L06 | 1 | 1 |
| L07 | 1 | 7 |
| L08 | 1 | 2 |
| L09 | 1 | 4 |
| L10 | 1 | 2 |

L03/L04 are deterministic guards (0 model calls expected). A complete journey (medical -> travel -> verifier ->
logistics) was never observed live, so its call count is UNKNOWN; the per-scenario cap is 25.

## Coverage check of the 130-call ceiling

Worst-case demand = 12 runs x 25 calls = 300 > 130. The ceiling therefore may
truncate an experiment if journeys complete; the harness records unexecuted runs (coverage report) rather than hiding
them. The harness maximum is 150 per authorisation. Correction to the earlier plan: 130 is not guaranteed to
cover all 12 runs; either accept recorded truncation, or raise to 150 (still < worst case).

## Experiments

| | Experiment A | Experiment B |
|---|---|---|
| Retrieval | `GOWELL_KB_RETRIEVAL=keyword` (explicit override) | `GOWELL_KB_RETRIEVAL=bm25` (now also the default) |
| Trace | `GOWELL_KB_TRACE=terms` (synthetic inputs only) | same |
| Calls | `max_total_calls` 130, `max_scenario_calls` 25 | same |
| Cost cap | `max_cost` per authorisation (see budget) | same |
| Output | `ai_service/evaluation/live_llm_runs_<date>/A/` | `.../B/` |

## Metrics the future report must capture

Successful / failed calls; model-call latency p50/p95/max (`model_rows.ms`) separately from end-to-end workflow
latency per run (harness step timings); time to first token: NOT AVAILABLE (non-streaming model calls); input /
output / total tokens; cost from reported usage x official price; cost per successful scenario; planner task success
(valid structured plan); tool-call success (lookups with results, unknown-category corrections); structured-output
validity; constraint violations (IC-1 / IC-2 codes, budget gate); retries (none by design) and failure categories
(429, 503, timeout, tool limit, schema error).
