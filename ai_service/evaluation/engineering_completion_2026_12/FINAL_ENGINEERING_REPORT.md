# GoWell MY engineering completion: final engineering report (2026-12-01)

**Package:** `ai_service/evaluation/engineering_completion_2026_12/`. Every number below comes from a result file in this package, and all of them are listed in `SHA256_MANIFEST.json`.

**Baseline:**
- Branch `overhaul/2026-11`, HEAD `c20b21c` (unchanged).
- The pre-existing uncommitted work (AG-11 fix, final_eval_v1, final_closure_2026_12) was preserved and built on.
- Free RAM was 5.6 GB at pre-flight and 5.0 GB before the full suite; the gate is 3.0 GB.

**Status key:** VERIFIED / PARTIALLY VERIFIED / NOT VERIFIED / BLOCKED / NOT APPLICABLE.

## Phase 1: Ground Truth v1.1 (VERIFIED)

See `gt_v1_1/GROUND_TRUTH_V1_1_REPORT.md`.

- v1.0 hash verified: `f51ccc35…c488`. v1.0 is unchanged.
- v1.1 hash: `e87b5572…fd0b` (it was `6a62e62d…6a2d` before the SVC-05 correction in `TARGETED_VERIFICATION.md`).
- D1–D6 implemented as additive fields. The v1.0 fields are identical across all 41 records.
- Validator: G1–G6 + V1–V10, PASS. 20 unit tests pass (18 at the full regression, plus 2 SVC-05 tests added by the targeted verification).
- Domain review and independent human review: **not performed**. They are recorded as such for 10 and 41 records respectively.

## Phase 2: controlled hybrid RAG integration (offline benchmark VERIFIED; hybrid runtime integration NOT COMPLETE)

> **Runtime capability (targeted verification).** At runtime only `keyword` and `bm25` execute. No dense encoder is generated, loaded or registered anywhere in the runtime, so `dense` and `hybrid` run as BM25 and no fusion happens. The dense and hybrid figures below are offline benchmark results computed with precomputed vectors. See `TARGETED_VERIFICATION.md` §3.

**Change.** New module `ai_service/src/agentic/tools/kb_retrieval.py` contains BM25 (FTS5), dense (cosine), RRF and the strategy switch. The existing tool calls it only when `GOWELL_KB_RETRIEVAL` is set to something other than `keyword`.
- **Default:** `keyword`, the production behaviour, unchanged. An unset or unknown value also means keyword.
- **No new dependency.** The main environment has no embedding runtime (onnxruntime is absent), so the runtime registers no dense encoder. `dense` and `hybrid` then run as `bm25`, and the tool says so in `retrieval_strategy` / `retrieval_note`. Dense and hybrid run fully only when an encoder is registered: in the tests a deterministic fake, in the evaluation the stored MiniLM vectors.

**Integration checks** (latest `rag/results/rag-integrated-20261201T143732Z.json`, 3 repeats; it supersedes `…140757Z`, and the integration checks are identical):

| Check | Result |
|---|---|
| P1: the integrated module reproduces the historical K-sweep rankings (288 query × method × variant lists) | **PASS**, 0 mismatches |
| P2: the real tool path (`kb_retrieval` = keyword / bm25 / hybrid) returns the same top-3 ids as the module (246 comparisons). For hybrid, this used an **injected** encoder serving the stored offline vectors: it shows the fusion code is correct, not runtime dense capability | **PASS** |
| P3: every returned id exists in the corpus with licence and verification metadata | **PASS** (101 unique ids) |
| Determinism across 3 repeats | PASS (the run aborts on any difference) |

**Metrics.** Ground Truth v1.1; natural-language queries; n = 36 answerable or conflicting. Standard metrics use the v1.0 labels and are therefore identical to the historical baseline.

| Method | R@3 | R@5 | R@10 | P@3 | MRR@3 | nDCG@3 | nDCG@5 | Hit@3 | GroupedR@3 | GroupedR@5 | AllCore@3 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| keyword (production) | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| bm25 | 0.821 | 0.880 | 0.985 | 0.324 | 0.796 | 0.785 | 0.816 | 0.889 | 0.819 | 0.875 | 0.778 |
| dense (offline) | 0.898 | 0.930 | 0.973 | 0.370 | 0.838 | 0.850 | 0.862 | 0.944 | 0.921 | 0.949 | 0.889 |
| **hybrid** (offline) | **0.922** | **0.939** | 0.971 | **0.380** | **0.931** | **0.918** | **0.925** | **0.972** | 0.917 | **0.958** | 0.889 |

**Other measurements:**
- **Keyword-style queries (sensitivity variant).** Keyword Hit@3 0.889, R@10 0.838; hybrid Hit@3 0.917, R@10 0.961.
- **Latency per query, p50 / p95 (n = 123).**

  | Method | p50 | p95 |
  |---|---|---|
  | keyword tool | 3.8 ms | 4.4 ms |
  | bm25 | 1.5 ms | 1.6 ms |
  | dense search (excluding query encoding) | 0.06 ms | 0.08 ms |
  | hybrid | 1.6 ms | 1.7 ms |

  Query encoding was measured at 12 ms p50 in final_eval_v1; it is excluded above because the vectors were precomputed.
- **Tokens:** not applicable; retrieval makes no LLM call. Context size of the top 3 is about 335–349 words for the ranked methods, and about 554 words at K = 5.
- **Unanswerable and out-of-scope queries (n = 5).** Keyword returns nothing (5/5 empty). BM25, dense and hybrid always return something (5/5), so retrieval cannot abstain: abstention has to happen at answer time (see `final_closure_2026_12` L-B: 3/3 correct abstentions).
- **Source confidence.** 44% of hybrid's top-3 chunks come from PARTIAL (community-edited) sources. Every returned id carries its verification status.
- **Not run:** reranking. None exists in the repository.
- **Not established by these numbers:** end-to-end answer quality.

## Phase 3: planner-to-retrieval integration (VERIFIED offline; live NOT VERIFIED)

**Path traced:** user request → `medical_dept` planner (`create_medical_agent`, `ToolCallLimitMiddleware(6, error)`) → `medical_knowledge_base(category, query)` → SQLite `WHERE category = ?` → keyword AND match → top 3 → ToolMessage → planner structured output → catalogue match → workflow result.

**Root cause of the earlier live failure.** It is not only the keyword method.
- The live planner sent the categories `hospitals` (×12), `treatments` (×4) and `orthopedics` (×2), read from `log/12_01_2026_18_40_30.log`.
- The knowledge base stores `hospital`, `treatment`, `doctor`, `accommodation`, `visa`, `airport` and `metadata`.
- The exact category filter therefore returned **zero rows for every lookup, whatever the query**.
- Contributing causes:
  - the tool schema described `category` only as "Medical knowledge category to search", with no list of values;
  - the planner prompt has no category guidance;
  - the strict AND keyword match also fails on sentence-like queries.

**Fixes** (smallest change, deterministic):
1. Category normalisation in the tool (`normalize_category`). It accepts the stored name, its plural with a trailing "s", and the reviewed synonyms `hotel` / `hotels` → `accommodation`. Anything else returns PARTIAL, with *"Unknown category 'orthopedics': no records were searched. Use one of: …"* and `available_categories`. Nothing is guessed. An empty knowledge base still reports "no match" (SYS-05).
2. The tool schema now lists the valid categories and says that specialties, places and needs belong in the query.
3. The optional ranked strategy from Phase 2.
4. A tool-limit failure now produces a specific message. A `ToolCallLimitExceededError` in the medical planner gives "the planner reached its knowledge-base lookup limit without finding matching records; no plan was made and nothing was invented", with `details.code = "tool_limit"`. It is still terminal and not retried.
5. The no-match message adds "Do not invent the missing details; say they were not found."

**Evidence:**
- **Tests.** `test_kb_retrieval_integration.py` has 27 tests. A real `create_agent` loop with the real tool and the real limit covers:
  - the live category pattern now returns evidence and metadata to the planner;
  - an unknown category gets a message the planner can act on;
  - the 6-call limit is still enforced;
  - through the graph, a tool-limit failure has the specific message and is not retried, and nothing is invented;
  - the keyword default still uses strict AND, and the other strategies stay within their category.
- **Replay** on a read-only copy of the runtime knowledge base (`agent/results/planner-replay-20261201T143606Z.json`; it supersedes `…141006Z`, which used L01's request text for L07's six lookups). The live categories are exact. The lookups were 18 executed in 3 runs: L01 #1, L01 #2 and L07, 6 each. The two that fail are #7 and #10 (`orthopedics`, L01 #2). The queries were **reconstructed** from the scenario's user input, because the live tool queries were not logged.

  | Configuration | Lookups with results (of 18) | Unknown-category messages |
  |---|---|---|
  | Before (exact category, keyword) | 0 | 0 |
  | After: normalisation + keyword (default) | **0** | 2 |
  | After: normalisation + bm25 | **16** | 2 |

  **Caveat:** the queries are reconstructed from each run's user input, because the real tool queries were not logged, so this replay does not prove live planner retrieval succeeds. **Finding:** category normalisation is necessary but not sufficient. With the default keyword strategy, a sentence-like query still matches nothing; with `GOWELL_KB_RETRIEVAL=bm25` the lookups return hospital and treatment records. BM25 ranks 2–3 contain weak matches (for example, IVF for a knee query), because there is no stop-word list. The planner and the catalogue match still have to judge relevance.
- **Live:** NOT VERIFIED. A live re-run of L01 with the fixes is a new live LLM evaluation, which this task does not authorise.

## Phase 4: agent workflow evaluation (VERIFIED offline / replay; live NOT RUN)

The re-run (`agent/scenario_rerun/`) covered the final_eval_v1 scenarios, security, AG-11, the retrieval-integration tests, GT v1.1, tool-call limits and the e5a workflow: **170 passed, 0 failed**. All 30 scenarios pass; SYS-14 is LIMITATION_CONFIRMED.

| Area | Covered by | Result |
|---|---|---|
| Answerable queries | AG-01, SYS-01 (×30), SYS-09; integration tests (relevant records retrieved) | PASS |
| Unanswerable / zero-result retrieval | SYS-05, AG-03, no-shared-word test, unknown-category test | PASS (PARTIAL; no records invented) |
| Conflicting evidence | GT v1.1 FRS-01–04 retained; answer-level conflict handling measured live earlier (1/3, `final_closure_2026_12`) | Retrieval PASS; answer level **NOT FIXED** |
| PARTIAL sources | `_verification_status` reaches the planner; AG-12 (suggestions not presented as verified) | PASS |
| Clinical safety boundary | AG-11 plus 51 AG-11 tests | PASS |
| Tool failures | SYS-06 (all 5 external tools fail closed), missing database is FAILED | PASS |
| Retry exhaustion / tool limit | AG-10 (×3), tool-limit tests L1–L7 plus the new graph test | PASS |
| Pause / resume | AG-08 (×3), AG-09 | PASS |
| Human confirmation boundaries | AG-07, AG-08, SYS-02 | PASS |

**Measurements:**
- Scripted journey latency (SYS-01, demo agents): p50 186 ms, p95 190 ms (n = 30).
- Tool calls, retrieval results and grounding: see Phase 3.
- Tokens and cost: **none** (no model calls in this cycle).
- The only live measurements are the earlier ones in `final_closure_2026_12`, which predate the fixes.

## Phase 5: browser E2E (PARTIALLY VERIFIED; authenticated BLOCKED)

Real Chromium against the local stack (demo backend with real Firebase auth configuration, `next dev`), with the network allow-list enforced. Raw files: `browser_e2e/junit_b3.xml` and `junit_signed_out.xml`.

| Suite | Tests | Passed | Failed | Skipped |
|---|---|---|---|---|
| B3 demo journey | 8 | 4 | 0 | 4 |
| Signed-out FC01–FC08 | 8 | 8 | 0 | 0 |
| **Total** | **16** | **12** | **0** | **4** |

**Count reconciliation with the earlier report.**
- The earlier raw files also show 16 tests: 12 passed, 4 skipped.
- The earlier wording "4 signed-in journeys skipped" is corrected to "4 tests that need the synthetic account skipped". Two of them are not signed-in journeys as such but still need the account email: `test_wrong_password_is_rejected_and_stays_on_login` and `test_an_unreachable_backend_shows_a_connection_error`.
- The other two are `test_signed_in_user_reaches_the_profile_and_plan_pages` and `test_synthetic_hotel_selection_resumes_the_session_on_the_real_backend`.
- Skip reason (exact): "set GOWELL_E2E_EMAIL and GOWELL_E2E_PASSWORD (synthetic demo account)".

**Blocked.** These are not set in the environment, `.env` or `frontend/.env.local` (key names checked, no values read):
- authenticated planning;
- SSE streaming in the UI;
- results;
- confirm / reject;
- pause / resume;
- history;
- AG-11 in the UI;
- error and recovery states.

No authentication was bypassed or mocked. Complete browser E2E coverage is **not claimed**.

## Regression (cross-phase)

| Suite | Before this cycle | Now |
|---|---|---|
| Backend full (RAM-gated, 5.0 GB free) | 2,998 / 0 / 16 skipped | **3,043 passed / 0 failed / 16 skipped** (+18 GT v1.1, +27 retrieval integration). The full suite was not re-run after the targeted verification, which changed only evaluation code and its tests; the 47 affected tests pass |
| Backend full, evidence closure (RAM-gated, 5.2 GB free) | 3,043 | **3,048 passed / 0 failed / 16 skipped** (+2 SVC-05, +3 category-consistency tests; `regression/backend_full_closure.log`) |
| Frontend unit | 340 | 340 / 0 |
| Frontend `tsc --noEmit` | n/a | exit 0 |
| Frontend lint (`next lint`) | n/a | no warnings or errors |
| Frontend build (`next build`, RAM-gated) | n/a | exit 0 |
| Python lint / type-check | — | NOT APPLICABLE: no tool is configured or installed; the changed files compile |
| RAG regression | historical K-sweep | identical rankings (P1) |
| Browser E2E | 12 / 0 / 4 | 12 / 0 / 4 |

Skips:
- 15 × "set GOCARE_TEST_POSTGRES_URI to a throwaway database";
- 1 × "REAL GEMINI API CALLS NOT AUTHORISED".

## Phase 6: evidence package

`EXECUTIVE_SUMMARY.md`, this report, `summary.json`, `CHANGE_MANIFEST.json`, `SHA256_MANIFEST.json`, `FAILED_AND_SKIPPED_REGISTER.md`, `REPRODUCTION.md`, `DEMO_READINESS.md`, `KNOWN_LIMITATIONS.md`, and the per-phase folders.


## RAG evaluation cycle (2026-12-01, latest): rigorous evaluation and evidence closure

**Reports:** `rag_eval/` (methodology, ground-truth audit, benchmark, statistics, runtime integration, answerability, performance, failure analysis, reproduction). Evidence classes are kept separate, as defined in `RAG_EVALUATION_METHODOLOGY.md` §8.

**Implemented:**
- `CHANGE_MANIFEST.json` now describes all changed paths, including the 5 earlier test files and `ai_service/evaluation/README.md`. It records the SHA-256 and line count of every code file, and `build_evidence.py` refuses to write it if a changed path is undescribed.
- Opt-in, privacy-safe retrieval tracing: `GOWELL_KB_TRACE`, off by default, never raw input (`kb_retrieval.py`; the tool wrapper in `medical_knowledge_base_tool.py`; `config.py`).
- 16 runtime-path integration tests (`test_planner_retrieval_runtime_path.py`): the real graph, agent, tool and KB fixture, with only the model scripted.
- Evaluation scripts: `rag_eval/audit_ground_truth.py`, `run_benchmark.py`, `run_answerability.py`, `run_performance.py`.

**Not implemented, by decision:**
- A runtime dense encoder. It would need new dependencies; a specification is in `RAG_RUNTIME_INTEGRATION_REPORT.md` §F.
- A persistent BM25 index (proposed).
- Weighted fusion and reranking (none exist; adding them would mean tuning on the test set).

**Measured:** see `EXECUTIVE_SUMMARY.md` (RAG evaluation cycle) and the `rag_eval` reports.

**Regression:** the full backend suite is **3,064 passed, 0 failed, 16 skipped** (`regression/backend_full_rag_cycle.log`; +16 runtime-path tests). The frontend was not changed and not re-run.
