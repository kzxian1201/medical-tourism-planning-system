# Live evaluation commands

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | Commands only - NOT EXECUTED |


Prerequisites: two authorisation files written and dated by the owner on the run day (format validated by
`harness.validate_authorisation`: `decision` = LIVE_RUN_AUTHORISED, `authorised_by`, `authorised_on` = `expires_on` =
run day, `planner_model`, `verifier_model`, `max_total_calls` <= 150, `max_scenario_calls` <= 25,
`max_cost` > 0, `pricing` per model, `output_limit_includes_thinking` = true, `scenario_set_sha256` = `dc7d099ea6a0686afabe2af2b942bf6f043f94ae828e4f8c1c0f1cb6e07960fa`).

Environment variables (names only): `GOWELL_TEST_GOOGLE_API_KEY` (in the isolated test credential file the harness
reads; never printed), `GOWELL_KB_RETRIEVAL`, `GOWELL_KB_TRACE`; the harness itself sets `GOWELL_ISOLATED_TEST_ENV`,
`GOWELL_LIVE_EVAL`, `GOWELL_LIVE_EVAL_AUTH`, `GOWELL_LIVE_EVAL_OUT`, `GOWELL_PIN_MODELS`, `GOWELL_MODEL_CALL_CAP`,
`GOWELL_MAX_COST`, `GOWELL_PRICING_JSON`, `GOWELL_OUTPUT_LIMIT_INCLUDES_THINKING`, `PLANNER_MODEL`, `VERIFIER_MODEL`.

Experiment A (from `harness.live_command()`, with the retrieval override):

```
GOWELL_KB_RETRIEVAL=keyword GOWELL_KB_TRACE=terms GOWELL_ISOLATED_TEST_ENV=1 GOWELL_LIVE_EVAL=1 GOWELL_LIVE_EVAL_AUTH=<authorisation file> GOWELL_LIVE_EVAL_OUT=<output dir> python scripts/ram_gated_run.py --log <ram gate log> -- .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -o addopts= ai_service/test/agentic/test_live_bounded_v1_harness.py::test_H3_live_pass
```

Experiment B:

```
GOWELL_KB_RETRIEVAL=bm25 GOWELL_KB_TRACE=terms GOWELL_ISOLATED_TEST_ENV=1 GOWELL_LIVE_EVAL=1 GOWELL_LIVE_EVAL_AUTH=<authorisation file> GOWELL_LIVE_EVAL_OUT=<output dir> python scripts/ram_gated_run.py --log <ram gate log> -- .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -o addopts= ai_service/test/agentic/test_live_bounded_v1_harness.py::test_H3_live_pass
```

Run A, read its coverage and ledger, then B. Never run both at once (RAM gate, rate limits).
