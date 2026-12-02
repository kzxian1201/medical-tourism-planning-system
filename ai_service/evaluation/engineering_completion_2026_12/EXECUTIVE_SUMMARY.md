# Executive summary: engineering completion (2026-12-01)

**Overall: PARTIALLY COMPLETE.** Five phases are verified offline. Browser E2E is partially verified (authenticated journeys are blocked by missing credentials). Live re-validation was not authorised.

| Phase | Verdict |
|---|---|
| 1. Ground Truth v1.1 | **VERIFIED.** v1.0 is unchanged (sha `f51ccc35…`); v1.1 has sha `e87b5572…` (SVC-05 corrected). D1–D6 are implemented; the validator passes; 20 tests pass. Domain and independent human review were not performed. |
| 2. Hybrid RAG integration | **Offline benchmark VERIFIED; hybrid runtime integration NOT COMPLETE.** The `GOWELL_KB_RETRIEVAL` flag defaults to keyword, unchanged. At runtime only keyword and bm25 execute; `dense` and `hybrid` fall back to bm25, with no dense embeddings and no fusion. Offline-only figures (precomputed vectors): hybrid nl R@3 0.922, R@5 0.939, MRR@3 0.931. The integrated code reproduces the historical rankings exactly. |
| 3. Planner-to-retrieval | **VERIFIED offline; live NOT verified.** Root cause: the planner sent `hospitals` / `treatments` / `orthopedics` to an exact category filter, so 0 rows were searched. Fixes: category normalisation, explicit rejection of unknown categories, one six-category list shared by the schema, the description and the feedback, and a specific tool-limit message. Replay over the 18 logged lookups: 0/18 before, 0/18 with the keyword default, 16/18 with bm25. The replay uses **reconstructed queries** (each run's user input); the real tool queries were never logged, so it does **not** prove live planner retrieval succeeds. |
| 4. Agent workflow | **VERIFIED offline.** 170 targeted tests pass; 30/30 scenarios (SYS-14 limitation confirmed). No live model calls. |
| 5. Browser E2E | **PARTIALLY VERIFIED.** 12 passed, 0 failed, 4 skipped (need `GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD`). Authenticated journeys BLOCKED. |
| 6. Evidence package | **COMPLETE.** |

**Regression:**
- Backend: 3,048 / 0 / 16 skipped (evidence closure run, after the category-consistency change; it was 3,043 at the phase-6 regression and 2,998 before the cycle).
- Frontend: 340/340; tsc, lint and build all pass.

**Remaining work, in order:**
1. Decide whether live uses `GOWELL_KB_RETRIEVAL=bm25`, then run one authorised live L01 re-run.
2. Run the signed-in browser journeys with the synthetic account.
3. Domain review (10 records) and primary-source verification (17 records).
4. Answer-level conflict handling (R3).


## RAG evaluation cycle (2026-12-01, latest)

See `rag_eval/RAG_*.md`. No model or network call, no cost.

| Area | Verdict |
|---|---|
| Ground truth | Mechanically valid: **PASS**. Semantically defensible for internal offline use: **PASS WITH LIMITATIONS** (41 queries; AI-authored; 16 of 36 scorable queries rest only on PARTIAL sources). Independent human or domain review: **NOT EVALUATED**. External or clinical claims: **FAIL** (not suitable) |
| Retrieval benchmark | Reproducible, uncertainty reported, baselines comparable: **PASS**. Judgments: **PASS WITH LIMITATIONS**. Leakage: **PASS WITH LIMITATIONS** (no tuning, no split; the v1.1 roles are post-hoc and disclosed) |
| Runtime RAG | Keyword and BM25: **PASS WITH LIMITATIONS**. Dense and hybrid runtime: **NOT EVALUATED** (not implemented; fall back to BM25). Planner query provenance: **BLOCKED** (no live run; tracing added) |
| End-to-end answers | Answerability, groundedness and citation correctness: **PASS WITH LIMITATIONS** (historical recorded live sample, re-scored; conflict flagged only 3/9). Human evaluation: **NOT EVALUATED** |
| Engineering readiness | Regression and evidence integrity: **PASS**. Production blockers: documented; **not production-ready** |

**Main numbers:**
- **Primary endpoint** (Recall@3, natural-language questions, n = 36): keyword 0.000; BM25 0.821 [0.699, 0.931]; dense_offline 0.898 [0.801, 0.977]; hybrid_offline 0.922 [0.838, 0.986].
- **Significance:** only keyword versus the others is significant (Holm p = 0.0006). BM25, dense and hybrid are not separable (Holm p 0.18–0.74).
- **Keyword-style queries:** keyword 0.838, BM25 0.852, hybrid 0.871.
- **Backend:** 3,064 passed, 0 failed, 16 skipped.
