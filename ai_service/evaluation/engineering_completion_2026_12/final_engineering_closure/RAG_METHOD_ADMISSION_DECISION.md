# RAG method admission decision

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | Decision record - recommendation, NOT an owner approval |


## BM25 admission gate

| Criterion | Result | Evidence |
|---|---|---|
| 1 Operationally available in the actual runtime | PASS | runtime probe: bm25 executes as bm25 |
| 2 Retrieval better or justified | PASS | +0.275 nDCG@3, CI [0.1466, 0.4117], Holm p 0.001 |
| 3 No unacceptable wrong-treatment retrieval | PASS | 0 records (IC-1) |
| 4 No unacceptable wrong-location retrieval | PASS WITH MITIGATION | retriever returns 18/54 wrong-city candidates (keyword 1/20); IC-2 blocks them from plans (tested) |
| 5 Acceptable unanswerable behaviour | PASS WITH MITIGATION | 4/9 return records, labelled 'ranked candidates, none confirmed'; IC-1/IC-2 gate plans; keyword 0/9 |
| 6 Latency / resources | PASS | p50 18.122 ms vs keyword 17.031 ms; no dependency |
| 7 Regression passes | PASS | 3141 passed / 0 failed / 16 skipped (225.8 s) |
| 8 Planner uses it without an experimental harness | PASS | `GOWELL_KB_RETRIEVAL=bm25`; real-agent tests rt06, IC-1 graph tests |

## Decision

- **BM25: ADMITTED** (offline gate passed; criteria 4 and 5 only with the deterministic IC-1/IC-2 mitigations).
- **Recommended default: BM25**, switched by the owner after the live LC-B run confirms it on real planner queries.
  **Current configured default: keyword (unchanged).** No default was switched in this mission.
- Dense, hybrid: **rejected for now** - not runtime ready; not separable from BM25 (hybrid - BM25 +0.045,
  CI [0.0, 0.1021]); they leak more on unanswerable queries (7/9).
- Reranking: not evaluated (no reranker; no evidence of need).

## Remaining risks

Live planner behaviour with ranked candidates is unmeasured; AI-authored queries; small cells (planner style n = 8);
wrong-city candidates still reach the planner when the user chose no city.

## Conditions for any future method change

1. A held-out improvement over the current default with a CI excluding 0 on a dataset version not used for tuning;
2. no increase in wrong-treatment records and no wrong-city record reaching a plan (IC-1/IC-2 tests green);
3. the method executes in the application runtime without fallback (runtime probe);
4. full regression green; 5. for dense/hybrid additionally: a shipped encoder with cached document vectors, memory and
startup measured in the application process, and owner approval of the new dependency.
