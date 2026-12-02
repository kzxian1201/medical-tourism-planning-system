# Failure and limitation register

| Field | Value |
|---|---|
| Evaluation date | 2026-12-02 |
| Code baseline | branch `overhaul/2026-11`, HEAD `c20b21c` plus the uncommitted working tree recorded in `CHANGE_MANIFEST.json` |
| Evidence class | Register |


| Id | Item | Class | Severity | Status |
|---|---|---|---|---|
| FL-01 | Ranked strategies (bm25/dense/hybrid) return records for unanswerable lookups (6/9/9 of 9) | OFFLINE_BENCHMARK | High if bm25 is enabled | OPEN (IC-1) |
| FL-02 | Tool calls ranked candidates "matching" (W12: hip -> knee) | DETERMINISTIC_TEST | High if bm25 is enabled | OPEN (IC-1) |
| FL-03 | No deterministic check that the proposed procedure equals the requested one | DETERMINISTIC_TEST | Medium | OPEN (IC-2 or owner acceptance) |
| FL-04 | Keyword default fails NL / planner phrasings (runtime-KB NL Hit@3 0.100) | OFFLINE_BENCHMARK | High for live planning | OPEN (ADR) |
| FL-05 | Live planner query text never observed | - | Blocks provenance | BLOCKED (LC-1) |
| FL-06 | Dense / hybrid not implemented at runtime; per-lookup document encoding would cost up to 579.99 ms | OFFLINE_BENCHMARK | - | NOT IMPLEMENTED (by decision) |
| FL-07 | Conflicting evidence flagged 1/3 live (FRS-02 consistent failure) | LIVE_MODEL_EVALUATION (1 Dec) | Medium | OPEN |
| FL-08 | No live journey has ever completed | LIVE_RUNTIME_EVALUATION (1 Dec) | High for claims | OPEN (LC-1) |
| FL-09 | Signed-in browser journeys | - | - | BLOCKED (credentials) |
| FL-10 | Memory-only checkpoints; Postgres start refused (P1-N1) | DETERMINISTIC_TEST | High for production | OPEN |
| FL-11 | All datasets AI-authored; no human / domain review | - | Limits claims | OPEN |
| FL-12 | Configured planner `gemini-3.7-flash` unpriced, never called | - | - | OPEN (owner) |
| FL-13 | bm25 rebuilds FTS index per lookup (160.749 ms p50 on airport) | OFFLINE_BENCHMARK | Low | OPEN (IC-3) |
| FL-14 | Status labels USER_SELECTED etc. are not runtime fields | inspection | Low | Documented |
| FL-15 | RAM headroom below 3 GB at times on the dev machine | environment | - | Managed by gate |

## Errata

- **ER-C1**: 1 Dec live report says L-A per-call latency "NOT MEASURED"; recorded rows contain it (derived in
  `LIVE_LLM_EVALUATION.md`). The 1 Dec file is left unchanged (historical results are preserved).
