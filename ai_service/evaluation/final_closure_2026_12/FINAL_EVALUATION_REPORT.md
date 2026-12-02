# GoWell MY: final closure evaluation report (2026-12-01)

**Package:** `ai_service/evaluation/final_closure_2026_12/`. Every number below is taken from the JSON and JUnit files listed in `EVALUATION_MANIFEST.json`.

## A. Executive summary: PARTIALLY COMPLETE

- **AG-11:** FIXED and verified in the runtime path.
- **Ground truth:** the review package is ready; human review is pending.
- **Offline RAG:** the K sweep is complete.
- **Live LLM:** both parts executed under budget with a free-tier key. They exposed a live-planner defect (knowledge-base lookups return 0 matches, so the planner hits its tool-call limit) and weak handling of conflicting evidence.
- **Browser E2E:** 12/12 signed-out scenarios passed. The signed-in core journeys are BLOCKED because the synthetic account credentials are not available.
- **Regression:** green.

Details: `EXECUTIVE_SUMMARY.md`.

## B. AG-11

See `AG11_CLINICAL_SAFETY_FIX.md` and `AG11_TEST_RESULTS.json`.

- **Root cause.**
  - The input guard treated clinical words as planning signals.
  - The existing MedicalSafetyPolicy only checks plan completeness, and the `policies/` package is not wired into the runtime.
  - Free text at a pause and redo text bypassed the guard altogether.
- **Files.**
  - New: `policies/clinical_boundary.py`.
  - Changed: `graph/graph.py` (input guard plus a backstop on the route into the medical planner), `main.py` (pause and redo paths), `decision_trace.py` (new `safety` section).
- **Tests.**
  - 51/51 AG-11 unit and runtime tests pass.
  - The previous evaluation's scenarios pass 30/30 on re-run; AG-11 moved from KNOWN_GAP to PASS.
  - Live: the gate declined all 6 clinical prompts and allowed the other 28.
- **Before / after.**
  - Before: planned as a normal request.
  - After: `status: blocked`, 0 planner calls, a clinician referral, and a structured trace record. Logistics requests are unaffected.
- **Limitations.**
  - The gate is rule-based, so paraphrases and Malay can be missed.
  - Mixed requests are blocked as a whole: PARTIALLY what the directive asks.
  - This is not a clinical-safety certification.

## C. Ground truth

See `GROUND_TRUTH_REVIEW_REPORT.md` and `ground_truth/ground_truth_review_recommendations.csv`.

- **Questions:** 41.
- **Automated checks:** all pass. There are 0 duplicates, 0 invalid ids, 0 quotes missing from their chunks, and every unanswerable question is genuinely absent from the corpus.
- **Proposals** (original labels unchanged):
  - SVC-05: 17 labelled chunks vs 2 defining chunks.
  - SVC-07: optionally add a label.
  - FRS-01: NEEDS_SOURCE_CLARIFICATION (a definitional conflict).
  - FAC-03: optional rewording.
- **Human review:** PENDING. 0 questions are human-confirmed.

## D. Offline RAG metrics

See `RAG_METRICS_REPORT.md` and `rag_metrics_results.json`. Natural-language queries, n = 36:

| Method | Recall@3 | Recall@5 | Recall@10 | P@3 | MRR@3 | nDCG@3 | Hit@3 | Hit@5 |
|---|---|---|---|---|---|---|---|---|
| A_R0 (existing keyword) | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| B_BM25 | 0.821 | 0.880 | 0.985 | 0.324 | 0.796 | 0.784 | 0.889 | 0.917 |
| C_DENSE (MiniLM) | 0.898 | 0.929 | 0.973 | 0.370 | 0.838 | 0.850 | 0.944 | 0.972 |
| D_HYBRID (RRF) | 0.922 | 0.939 | 0.971 | 0.380 | 0.931 | 0.918 | 0.972 | 0.972 |

- **Keyword queries.** A_R0 equals BM25 at Hit@3 (0.889 each). Hybrid's Hit@3 is 0.917, and its recall at K = 5 is 0.953.
- **Reranking:** NOT RUN, because none exists.
- **Abstention.** A score threshold cannot separate unanswerable questions: 24 of 36 answerable queries score at or below the highest unanswerable score.

## E. Live LLM evaluation

See `LIVE_LLM_EVALUATION_REPORT.md` and `live_llm_results.json`.

| | L-B grounded answers | L-A agent workflow |
|---|---|---|
| Model | gemini-3.5-flash-lite (attempt 1 with gemini-3.6-flash ended at its free-tier daily quota of 20) | gemini-3.5-flash-lite (pinned) |
| Requests | 64 sent: 59 OK, 5 failed (503), 0 skipped | 12 runs, 33 model calls |
| Tokens | 87,576 in / 4,939 out / 0 thinking | 76,436 in / 914 out (7 calls without usage) |
| Latency | P50 1,252 ms; P95 6,997 ms (n = 59) | 46 s wall time for all 12 runs; per call NOT MEASURED |
| Quality | Answerable 18/18; clinical 6/6 declined; unanswerable 3/3; conflict 1/3 | 3 PASS, 6 FAIL, 3 UNCERTAIN; no normal journey completed (0-match KB lookups, then the tool-call limit) |
| Stability (5 queries × 3 runs) | Labels and facts identical in every run (FRS-02 consistently wrong) | n/a |

**Cost.**
- USD 0.5338 list-price accounting in total, of which about USD 0.07 is usage-based.
- **USD 0 billed** (free tier).
- **USD 9.47 remaining** against the USD 10 hard limit.
- The configured planner `gemini-3.7-flash` was not called, because it has no official price.

## F. Browser E2E

See `BROWSER_E2E_REPORT.md` and `browser_e2e_results.json`.

- **Core (Stage 1):**
  - B3 signed-out tests: 4 passed.
  - New signed-out scenarios FC01–FC08: 8 passed.
  - Signed-in journeys: **4 skipped / BLOCKED**, because there are no synthetic account credentials.
- **Expanded (Stage 2) and reliability (Stage 3):** NOT RUN, because Stage 1 is blocked.
- **Important failure.** A first-run expectation error in FC01/FC02 was corrected, and the screenshots are kept.
- **Artefacts:** `browser_e2e/artifacts/`, `browser_e2e/junit_*.xml`.

## G. Agent and context performance

See `CONTEXT_TOKEN_ANALYSIS.md`.

- **Planner input.** About 2,690 tokens on the first call, growing by about 100 tokens per tool round trip.
- **Wasted tool calls.** The live planner made 7 wasted knowledge-base calls per run.
- **Answer context.** It costs about 200–230 tokens per chunk. N = 5 gave the best quality per token on the sample.
- **Cost guard.** It over-reserves input about 8.4 times, by design.
- **Recommendations:**
  - R1: make planner knowledge-base lookups robust to model phrasing.
  - R2: give the tool-call-limit failure a specific user message.
  - R3: add an explicit conflict check before answering.
  - R4: use N = 5 as the default.

## H. Regression

See `SYSTEM_REGRESSION_REPORT.md`.

| Suite | Baseline | Now |
|---|---|---|
| Backend full | 2,947 passed / 0 failed / 16 skipped | **2,998 / 0 / 16** (+51 AG-11 tests) |
| Frontend unit | 340 | 340 / 0 |
| Agent + system scenarios | 30 (AG-11 KNOWN_GAP) | 30 / 0 (AG-11 PASS) |
| Browser E2E | not run | 12 passed / 0 failed / 4 skipped |

There are no new or pre-existing failures.

## I. Evidence package

Everything below is under `ai_service/evaluation/final_closure_2026_12/`.

- **Reports:** `FINAL_EVALUATION_REPORT.md`, `EXECUTIVE_SUMMARY.md`, `AG11_CLINICAL_SAFETY_FIX.md`, `GROUND_TRUTH_REVIEW_REPORT.md`, `RAG_METRICS_REPORT.md`, `LIVE_LLM_EVALUATION_REPORT.md`, `BROWSER_E2E_REPORT.md`, `CONTEXT_TOKEN_ANALYSIS.md`, `SYSTEM_REGRESSION_REPORT.md`, `KNOWN_LIMITATIONS.md`.
- **Machine-readable:** `AG11_TEST_RESULTS.json`, `rag_metrics_results.json`, `live_llm_results.json`, `browser_e2e_results.json`, `BASELINE_MANIFEST.json`, `EVALUATION_MANIFEST.json`.
- **Raw:**
  - `ag11/junit_ag11.xml`
  - `agent_system_rerun/`
  - `ground_truth/`
  - `rag/results/rag_ksweep_*.json`
  - `live/results/` (per-request rows, budget ledger, `agent_live/`)
  - `browser_e2e/` (screenshots, console logs, JUnit)
  - `regression/` (full log and JUnit)
- **Code:** `rag/run_rag_ksweep.py`, `live/{preflight_models,budget,run_live_rag,summarize_live_rag}.py`, `ground_truth/build_review.py`, `build_evidence.py`.

## J. Remaining risks and limitations

See `KNOWN_LIMITATIONS.md`.

- **Verified fix:** AG-11.
- **Unresolved:**
  - The live planner's knowledge-base and tool-limit failure.
  - Conflict handling in answers.
  - Memory-only persistence and a single worker.
  - Ground-truth human review.
  - Signed-in browser journeys.
  - Paid-tier and configured-model live behaviour.
  - No medical-domain review.
- **Not production-ready.**

## K. Recommendation

**Complete a small number of specifically identified blockers:**

1. Fix planner knowledge-base lookups so a live journey can complete, then re-run L01. This addresses a demonstrated critical defect.
2. The owner reviews the ground truth.
3. Run the signed-in browser journeys with the synthetic account.

After that, freeze and move to interview preparation. No broader development is recommended.
