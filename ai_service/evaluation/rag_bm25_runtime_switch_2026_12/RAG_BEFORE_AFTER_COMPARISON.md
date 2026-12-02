# RAG before / after comparison

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | HISTORICAL OFFLINE_BENCHMARK + new DETERMINISTIC_TEST |


## 1. Historical benchmark (RKB-PQ v1.0 held-out, n = 40; final engineering closure run, not re-executed)

nDCG@3: keyword 0.668, bm25 0.943, dense 0.937, hybrid 0.988.
Error counts (records): wrong-city keyword 1/20, bm25 18/54;
unanswerable queries returning records keyword 0/9, bm25 4/9;
hybrid vs bm25 +0.045, Holm p 0.2374 (not significant).
Rankings are unaffected by this workstream (only the default and the status/message of unresolved ranked lookups changed).

## 2. Reviewed KB lookup dataset (`kb_lookup_cases.json`, 30 cases, sha `26179563f0ac`) - new run, same evaluator

| Metric | keyword (rollback) | bm25 (new default) |
|---|---|---|
| Top-1 (answerable) | 21/21 | 21/21 |
| Recall@3 / MRR | 1.0 / 1.0 | 1.0 / 1.0 |
| Abstention (empty result) on not_in_kb | 6/6 | 3/6 |
| Unresolved status on not_in_kb + ambiguous (empty or PARTIAL) | 6/9 | 6/9 |
| Ambiguity safe (evaluator) | 3/3 | 2/3 |
| Provenance date faithful (records) | 30/30 | 63/63 |

Per-case status (not_in_kb / ambiguous): bm25 KB-18 success (3), KB-19 success (3), KB-20 success (3), KB-21 partial (3), KB-22 partial (3), KB-23 partial (3), KB-24 partial (0), KB-25 partial (0), KB-26 partial (0).

## 3. New safety fix found by this comparison

Before the fix, bm25 returned three unrelated hospitals for KB-21..23 (Mount Elizabeth, Bumrungrad, Pantai Kuala
Lumpur - not in the KB) with status SUCCESS. Now a ranked lookup is SUCCESS only if some returned record contains every
query word; otherwise PARTIAL with "may not be in the knowledge base ... do not present any of them as the requested
one". Result: not_in_kb cases unresolved 6/6 under both strategies. The 3 ambiguous `Gleneagles`-type cases are
SUCCESS under both strategies (pre-existing; the catalogue's strict rule refuses ambiguous names).

## 4. How downstream constraints handle the known BM25 risks

| Risk | Handling |
|---|---|
| Wrong-city records | IC-2 removes clinics / rejects hotels outside the chosen city (deterministic); with no chosen city nothing filters by city |
| Records for unanswerable queries | PARTIAL status + explicit message; IC-1 removes different-procedure treatment records |
| Hybrid vs BM25 not significant | no runtime dense/hybrid introduced |
| **Residual**: provider substitution (e.g. Prince Court offered when Pantai was asked, same city) | not deterministically blocked; tool says unresolved; the user sees the proposed hospital name at the approval pause |
| **Residual**: consumers that treat "any record" as "answer" (the historical `agent_arch` harness does) | no runtime code does; harness pinned to keyword |

Offline nDCG@3 does not prove end-to-end agent quality; live behaviour with BM25 is NOT VERIFIED.
