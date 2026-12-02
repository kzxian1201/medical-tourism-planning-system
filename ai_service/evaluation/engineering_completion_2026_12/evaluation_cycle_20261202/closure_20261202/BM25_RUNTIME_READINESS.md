# BM25 runtime readiness

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (`CHANGE_MANIFEST.json`) |
| Evidence class | OFFLINE_BENCHMARK (real tool) + DETERMINISTIC_TEST; no live call |
| Post-fix run | `rkb-pq-20261202T040112Z.json` (sha `451a4c83d72e`) |
| Pre-fix run | `rkb-pq-20261202T034326Z.json` (preserved) |
| Ranked texts identical before/after | True |


## 1. Runtime KB retrieval (RKB-PQ v1.0 held-out, nDCG@3, n = 40)

| Method | Before IC-1 | After IC-1 |
|---|---|---|
| keyword | 0.668 | 0.668 |
| bm25 | 0.930 | 0.943 |
| dense | 0.937 | 0.937 |
| hybrid | 0.979 | 0.988 |

Holm-adjusted p after IC-1: keyword vs hybrid 0.0006, keyword vs bm25 0.001, keyword vs dense 0.0084, dense vs hybrid 0.0519, bm25 vs hybrid 0.2374, bm25 vs dense 0.8887.
Answerable Hit@3 (all, n = 59): keyword 0.712 -> 0.712, bm25 0.983 -> 0.983, dense 0.983 -> 0.983, hybrid 1.000 -> 1.000.

## 2. Unanswerable / out-of-scope (n = 9): lookups returning any record

| Method | Before | After | Still returning (ids) |
|---|---|---|---|
| keyword | 0 | 0 |  |
| bm25 | 6 | 4 | H17, H26, T16, A07 |
| dense | 9 | 7 | H17, H18, H26, T14, T16, D07, A07 |
| hybrid | 9 | 7 | H17, H18, H26, T14, T16, D07, A07 |

What remains is no longer a *different-procedure* record: unknown hospital names (H17) and towns (H18, A07)
return records of other places (location identity, IC-2); `dermatologist` (D07, doctor category) returns other
specialists under dense/hybrid; `cataract surgery` (T14) keeps two treatment records the rule cannot classify
(screening, fertility: UNDETERMINED, kept by design). The two clinical questions (H26, T16) are tool-level probes;
whether the AG-11 gate stops these exact phrasings before the planner was not tested in this closure.

## 3. H-2 / IC-1 intent isolation

Incompatible treatment records returned (rule applied to query vs record name): keyword 0 -> 0, bm25 11 -> 0, dense 30 -> 0, hybrid 32 -> 0.
`hip replacement` (T12) now returns nothing under every method; the H-2 invariant "a hip query never reaches a knee
record" holds for bm25, dense and hybrid as well as keyword.

## 4. Planner handling of empty or rejected retrieval

Deterministic (real graph, scripted model): rejected-only lookups say "different procedure ... do not offer them";
a planner that still proposes the other procedure is stopped with `treatment_intent_mismatch`; an empty result with
no option ends `failed` with nothing invented (IC-1 tests 3, 10; W11, W12).

## 5. Keyword rollback

Unchanged results and message (`test_keyword_rollback_unchanged`; keyword rows identical before/after above).
Rollback = unset `GOWELL_KB_RETRIEVAL`.

## 6. Latency after IC-1 (tool call, excl. encoding)

| Method | p50 ms | p95 ms | max ms |
|---|---|---|---|
| keyword | 9.055 | 13.427 | 22.594 |
| bm25 | 9.819 | 13.892 | 110.28 |
| dense | 9.938 | 14.387 | 30.86 |
| hybrid | 9.85 | 13.443 | 100.647 |

## 7. Regression

Full backend: 3109 passed / 0 failed / 16 skipped (221.2 s) (2 Dec before IC-1: 3076 passed / 0 failed / 16 skipped (234.9 s)). RAM gate log: `regression/ram_gate.jsonl`.

## Readiness verdict

**BM25 is technically ready to be the default, pending owner approval** - IC-1 closes the blocking safety defect at
runtime-code level, retrieval quality is unchanged or better, keyword rollback is intact. What is NOT established:
behaviour on real planner queries (no live run), abstention for unknown places (section 2, IC-2 territory).
BM25 has NOT been enabled.
