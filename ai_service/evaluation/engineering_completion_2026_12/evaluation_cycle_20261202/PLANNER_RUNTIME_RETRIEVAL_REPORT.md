# Planner runtime retrieval

| Field | Value |
|---|---|
| Evaluation date | 2026-12-02 |
| Code baseline | branch `overhaul/2026-11`, HEAD `c20b21c` plus the uncommitted working tree recorded in `CHANGE_MANIFEST.json` |
| Evidence class | HISTORICAL_RECORDED_OUTPUT (categories) + DETERMINISTIC_TEST + OFFLINE_BENCHMARK |
| Live planner calls this cycle | 0 (budget gate) |


## What is actually known about live planner queries

From the 1 Dec live pass (gemini-3.5-flash-lite), the application log recorded the **category** of each of the
18 lookups the planner made - exact - and **not the query text** (`ACTUAL_QUERY_DISTRIBUTION.csv`):
hospitals 12, treatments 4, orthopedics 2.
None of those categories existed in the KB (stored: `hospital`, `treatment`); all returned 0 rows; the planner
retried until the 6-call limit. The category defect is fixed offline (normalisation + explicit unknown-category
feedback), verified by deterministic tests.

So the answers to the directive's questions are:

| Question | Answer | Evidence |
|---|---|---|
| What does the planner actually search for? | **Unknown** (text never logged) | BLOCKED |
| Correct category? | No, in 18/18 live lookups (plural / specialty names) | HISTORICAL_RECORDED_OUTPUT |
| Does normalisation preserve intent? | `hospitals`->`hospital`, `treatments`->`treatment`; `orthopedics` -> explicit unknown-category message | DETERMINISTIC_TEST (rt02, W09) |
| Category restriction effects | the procedure-in-hospital-category shape (H15) defeats keyword and bm25 | OFFLINE_BENCHMARK |
| BM25 > keyword on actual planner queries? | On the reconstructed replay 16/18 vs 0/18; on actual text **unknown** | replay = reconstructed |
| Would dense/hybrid help actual planner retrieval? | Plausibly for semantic-gap phrasings (planner-style cell); not shown | OFFLINE_BENCHMARK |
| Repeated tool calls? | Yes live (6+1 per run); now a terminal `tool_limit` with a specific message | W10, rt08 |
| Irrelevant results selected? | Not observable live; under bm25 irrelevant results are presented as "matching" (W12) | DETERMINISTIC_TEST |
| No-result handling? | Tool says "do not invent"; planner returning no option ends `failed`, no plan invented (W11) | DETERMINISTIC_TEST |

## Tracing readiness

`GOWELL_KB_TRACE=fingerprint|terms` (default off) records per lookup: requested and effective category, configured
and effective strategy, number of normalised terms, a 16-hex SHA-256 fingerprint, result ids, status, latency; `terms`
adds the normalised terms. Raw user input is never recorded. The fingerprint is pseudonymous, not anonymous (short
queries can be guessed). Verified by `test_planner_retrieval_runtime_path.py` (real agent, scripted model). Planner
query provenance needs one authorised live run with `terms` on synthetic inputs (LC-1 in `LIVE_BUDGET_PROPOSAL.json`).

**Verdict: Planner Query Provenance BLOCKED; Runtime Retrieval PASS WITH LIMITATIONS.**
