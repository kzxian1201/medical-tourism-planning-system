# Final completion matrix

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | Classification |


| Workstream | Implementation | Tests | Evidence | Status |
|---|---|---|---|---|
| IC-1 treatment identity | done (2 boundaries) | 33 passed / 0 failed / 0 skipped (2.3 s) | closure_20261202 + this package | PASS |
| IC-2 clinic city | done (medical boundary + hotel city) | 32 passed / 0 failed / 0 skipped (1.7 s) | IC1_IC2 report | PASS |
| IC-2 accessibility | done (selection + verifier pre-check) | 32 passed / 0 failed / 0 skipped (1.7 s) | IC1_IC2 report | PASS |
| Intent sovereignty (hard constraints) | treatment, origin, destination, clinic/hotel city, accessibility, budget, dates | IC-1/IC-2 + existing | IC1_IC2 report | PASS |
| Keyword retrieval | default, unchanged | regression | RAG reports | PASS |
| BM25 retrieval | runtime genuine, selectable | RKB-PQ + runtime probe | RAG reports | PASS |
| Dense retrieval | offline only; not runtime ready | benchmark (precomputed vectors) | RAG_RUNTIME_READINESS | PARTIAL |
| Hybrid retrieval | offline only; not runtime ready | benchmark (precomputed vectors) | RAG_RUNTIME_READINESS | PARTIAL |
| RAG admission decision | BM25 admitted; default unchanged pending owner | gate 8 criteria | RAG_METHOD_ADMISSION_DECISION | PASS |
| Live LLM evaluation | package ready | none | LIVE_EVALUATION_READINESS | NOT EXECUTED |
| Authentication | backend-enforced | 107 passed / 0 failed / 0 skipped (41.9 s) | auth audit + smoke | PASS |
| Session ownership | per-uid registry, memory only | 107 passed / 0 failed / 0 skipped (41.9 s) | auth audit | PASS |
| Signed-in E2E | tests exist | not run | SIGNED_IN_E2E_RESULTS | BLOCKED |
| Backend regression | - | 3141 passed / 0 failed / 16 skipped (225.8 s) | FULL_REGRESSION_REPORT | PASS |
| Frontend regression | - | unit 340/340, tsc/lint/build exit 0/0/0 | FULL_REGRESSION_REPORT | PASS |
| Demo verification | demo-mode backend + replay | smoke + capture | FINAL_DEMO_VERIFICATION | PARTIAL |
| Evidence integrity | SHA256SUMS.txt | verified by builder | this package | PASS |

**Engineering closure: A. ENGINEERING CLOSURE COMPLETE** - all in-scope offline implementation, tests, regression and evidence pass.
External operations are separately identified and NOT represented as complete: live LLM evaluation (NOT EXECUTED),
signed-in E2E (BLOCKED); dense/hybrid are PARTIAL by decision (not runtime ready).

**Production readiness: LIMITED DEMO READY** (demo mode with disclosure). Not production ready.
