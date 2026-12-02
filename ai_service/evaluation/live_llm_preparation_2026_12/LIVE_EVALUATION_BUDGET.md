# Live evaluation budget

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | Calculation from official prices (2026-12-02) and the 1 Dec cost-guard ledger - NOT an authorisation |


Inputs: largest 1 Dec reservation bound 32,891 input tokens / 8,192 output tokens per call (`max_output_tokens`
8192, thinking included); observed input tokens per call p50 2,938, observed output tokens max 73.

| Model | Per-call guard bound | 130 calls, uncapped worst case | Expected per call | Expected per 130 calls |
|---|---|---|---|---|
| gemini-3.5-flash-lite | USD 0.0303 | USD 3.95 | USD 0.00106 | USD 0.138 |
| gemini-3.8-flash | USD 0.0554 | USD 7.2 | USD 0.00248 | USD 0.322 |

Because the uncapped worst case exceeds USD 1.50 for both models, the cost guard's `max_cost` (USD 1.50 per experiment,
USD 3.00 total) is the binding stop: the guard refuses any request whose reservation would exceed it, so spend can
never exceed USD 3.00. With `gemini-3.8-flash` the cap may stop an experiment after roughly 27 worst-case calls (reservations
are released to actual usage after each response, so in practice far more). Expected billed amount: USD 0 if the key is
free tier (to be re-checked on the run day). The proposed USD 3.00 remains a planning ceiling, not an authorisation.
