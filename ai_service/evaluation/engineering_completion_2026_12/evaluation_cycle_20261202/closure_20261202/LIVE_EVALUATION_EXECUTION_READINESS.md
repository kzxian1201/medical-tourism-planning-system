# Live evaluation execution readiness

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (`CHANGE_MANIFEST.json`) |
| Evidence class | Preparation only - NO live call, no billing |
| Plan | `LIVE_EXECUTION_PLAN.json` |


| Item | Status |
|---|---|
| Provider | Google Gemini API via `google-genai`; key `GOWELL_TEST_GOOGLE_API_KEY`, isolated mode (`GOWELL_ISOLATED_TEST_ENV=1`); free tier on 2026-12-01 |
| Model availability | **Not re-checked** (a `models.list` call is an API call; not made). Last seen 2026-12-01: all configured models listed |
| Model | `gemini-3.5-flash-lite` planner + verifier, pinned (`GOWELL_PIN_MODELS=1`); `gemini-3.7-flash` excluded (unpriced) |
| Pricing | {"gemini-3.5-flash-lite": {"input_per_1m": 0.3, "output_per_1m": 2.5}} per 1M tokens, source aistudio.google.com/docs/pricing (read 2026-12-01; output price includes thinking tokens); **must be re-read on the run day** |
| Call allocation | 260 total = 2 runs x 130 (`max_total_calls`), 25 per scenario; harness ceiling 150/25 - **the 2 Dec single-run 260 plan was not executable** |
| Budget | USD 3.00 total = 2 x USD 1.50 `max_cost` (cost guard per process) |
| Per scenario | L01-L10 once per run (10 scenarios, scenario sha `dc7d099ea6a0`); 1 Dec runs used 0-7 calls each |
| Retry | no SDK retry (`max_retries_per_model` = 1); 429/503 recorded as failures, not retried |
| Token accounting | reported usage per call (`model_rows`); calls without usage are charged their full reservation |
| Cost guard | pre-dispatch reservation (bytes-bounded input + `max_output_tokens`, thinking included); refuses before exceeding `max_cost`; trips on usage above bound. Historical max bound per call USD 0.0303 -> worst case per run USD 3.95, so the USD 1.50 cap is the binding stop. Verified offline by `test_live_eval_guards.py` (in the full suite) |
| Expected measurements | per-call model latency + tokens; per-lookup retrieval latency, strategy, terms, result ids (trace=terms); per-step outcomes. Not measured: SSE time-to-first-byte, browser latency |
| Synthetic data | `scenarios_v1.json` only (synthetic; sha-checked by the harness); no personal or patient data |
| Stop conditions | cost guard: the next reservation would exceed max_cost (pre-dispatch refusal); cost guard trips if reported usage exceeds its bound (all further requests refused); GOWELL_MODEL_CALL_CAP reached (max_total_calls); max_scenario_calls reached for a scenario; authorisation outside authorised_on..expires_on; missing owner-confirmed price for a pinned model; free RAM < 3.0 GB (ram_gated_run start gate); any non-synthetic input (scenario sha mismatch); provider reports a paid-tier charge when free tier was expected (stop and report) |
| Owner must provide | a new authorisation file per run (decision LIVE_RUN_AUTHORISED, authorised_on/expires_on = run day, models, caps, pricing, output_limit_includes_thinking=true); confirmation the free-tier GOWELL_TEST_GOOGLE_API_KEY may be used; approval of GOWELL_KB_TRACE=terms on the synthetic scenarios |

Readiness: **READY TO EXECUTE once authorised**, with the two-run split. Nothing was executed.
