# Owner approval required: live evaluation

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | Approval request - nothing executed |


**Live execution requires separate, explicit owner approval. This package authorises nothing.**

| Item | To approve |
|---|---|
| Model | `gemini-3.5-flash-lite` (historical candidate; combined structured output + tools UNVERIFIED) or `gemini-3.8-flash` (recommended; combination documented as Preview) |
| Calls | Experiment A <= 130, Experiment B <= 130 (harness max 150 each) |
| Spend cap | USD 1.50 per experiment (`max_cost`), USD 3.00 total; cost guard enforced pre-dispatch |
| Data | synthetic scenarios L01-L10 only; `GOWELL_KB_TRACE=terms` on synthetic inputs |
| Credential | the isolated `GOWELL_TEST_GOOGLE_API_KEY`; confirm free or paid tier |
| Price | re-read the official pricing page on the run day and enter it in both authorisation files |
| Outputs | per-call tokens/latency, traces, scored checks, ledger; report per `LIVE_EVALUATION_EXECUTION_PLAN.md` |
| Containment | pinned model, call caps, cost guard, no retry, RAM gate; stop on any unexpected charge |
