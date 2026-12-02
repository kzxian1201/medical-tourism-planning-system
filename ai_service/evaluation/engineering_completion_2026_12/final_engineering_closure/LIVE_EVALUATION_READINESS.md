# Live evaluation readiness

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | Preparation only - no live call |
| LIVE_EVALUATION_STATUS | **READY_FOR_OWNER_APPROVAL** |


## Model and pricing (official pages read 2026-12-02; `live/external_sources_2026-12-02.json`)

| Model id | Officially listed | Status | Paid USD / 1M in | Paid USD / 1M out (incl. thinking) | Free tier |
|---|---|---|---|---|---|
| gemini-3.7-flash | False | - | - | - | - |
| gemini-3.6-flash | True | Stable | 0.75 | 3.75 | True |
| gemini-3.5-flash-lite | True | Stable | 0.3 | 2.5 | True |
| gemini-3.8-flash | True | Stable | 0.75 | 3.75 | True |

**Finding:** the configured planner default `gemini-3.7-flash` is not on the official models page. Live runs must pin a
listed model (`gemini-3.5-flash-lite` proposed). Availability to the test key itself was not re-checked (that needs an
API call). Model ids and fallbacks in `config.py` were not changed.

## Harness (unchanged, `ai_service/evaluation/live_bounded_v1/harness.py`)

- Hard caps: 150 calls per authorisation, 25 per scenario; authorisation must be dated today,
  name pinned models with positive prices, confirm thinking is inside the output limit, and match the scenario sha.
- Model pinning (`GOWELL_PIN_MODELS=1`), call cap, pre-dispatch cost guard (`GOWELL_MAX_COST`), isolated credential
  (`GOWELL_TEST_GOOGLE_API_KEY` only; full `.env` never parsed), no SDK retry (`max_retries_per_model` = 1).
- Results: per call model id, node path, latency, input/output tokens, usage flag; per run step outcomes, checks,
  cost-guard ledger; with `GOWELL_KB_TRACE=terms` per lookup the normalised terms, strategy, result ids, latency.

## Execution package

| Item | LC-A (keyword) | LC-B (bm25) |
|---|---|---|
| Scenarios | L01-L10, synthetic (`scenarios_v1.json`) | same |
| Env | `GOWELL_KB_RETRIEVAL=keyword`, `GOWELL_KB_TRACE=terms` | `GOWELL_KB_RETRIEVAL=bm25`, `GOWELL_KB_TRACE=terms` |
| `max_total_calls` / `max_scenario_calls` | 130 / 25 | 130 / 25 |
| `max_cost` | USD 1.50 | USD 1.50 |
| Model | gemini-3.5-flash-lite (planner + verifier) | same |

Command (per run, from `harness.live_command()`):

```
GOWELL_ISOLATED_TEST_ENV=1 GOWELL_LIVE_EVAL=1 GOWELL_LIVE_EVAL_AUTH=<authorisation file> GOWELL_LIVE_EVAL_OUT=<output dir> python scripts/ram_gated_run.py --log <ram gate log> -- .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -o addopts= ai_service/test/agentic/test_live_bounded_v1_harness.py::test_H3_live_pass
```

Cost: 1 Dec per-call cost-guard bound USD 0.0303 -> worst case per run 130 x bound = USD 3.95, so the
USD 1.50 `max_cost` is the binding stop (USD 3.00 total). Expected usage at list price: about USD 0.00163 per
call (p50 input 2938 tokens, ~300 output) = about USD 0.21 per run. Billed: USD 0 if the key is still
free tier (free-tier prompts may be used by the provider: synthetic inputs only). USD 3.00 remains sufficient as a cap.

Stop conditions: cost guard refusal or trip; call cap; per-scenario cap; authorisation date; missing price; RAM
< 3 GB at start; scenario sha mismatch; any paid charge where free tier was expected. Failure handling: no retry;
failed calls recorded and charged their full reservation in the ledger; the run reports what was not executed.
