# Live LLM evaluation preparation

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | Preparation only |
| Live API calls | 0 |
| API cost | USD 0 |
| LIVE_EVALUATION_STATUS | PREPARED - NOT EXECUTED |


- Harness, adapters, structured-output and tool paths, timeouts, retry, token accounting, cost guard and caps were
  inspected (see `MODEL_COMPATIBILITY_MATRIX.md`, `LIVE_EVALUATION_EXECUTION_PLAN.md`); nothing was changed in them.
- Official sources were read on 2026-12-02 (`sources/official_model_capabilities_2026-12-02.json`). Findings: the configured
  default `gemini-3.7-flash` is not a listed model; `gemini-3.5-flash-lite` lacks documented support for structured output combined
  with tools; `gemini-3.8-flash` has it (Preview).
- The 130-call ceiling does not guarantee full coverage (worst case 300 calls); truncation would be recorded.
- Commands, budget and approval items are in the sibling files. No secret appears in this package.
