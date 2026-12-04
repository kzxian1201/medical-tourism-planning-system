# 01 — Baseline and change inventory (2026-12-04)

Evidence class: **STATIC_INSPECTION** (git, file inventory), recorded before any change in this sprint.

## Git state (verified)

| Item | Value |
|---|---|
| Branch | `overhaul/2026-11` |
| HEAD | `1aea18b` = `main` = `origin/main` = `origin/overhaul/2026-11` (no remote movement since 2026-12-02) |
| Staged changes | none |
| Unstaged tracked changes | 14 files (the 2026-12-03 sprints), preserved |
| Untracked | 27 entries, including the 2026-12-03 modules, tests, evaluation packages, the evidence package `2026-12-master-reliability-evaluation/`, and the owner's own untracked files (`1`, `c`, `Claude outputs/`, `GoWell MY UIUX.pdf`, `current uiux.odp`, the demo `.webm`, `docs/reference/*`), none touched |
| RAM before heavy work | 4.0–4.2 GB free (gate 3 GB); suites run one at a time |

## What already existed and was reused (not rebuilt)

| Area | Existing implementation | State found |
|---|---|---|
| Model registry | `model_registry.py`: 10 records, per-capability V/U/X/D, `verification_status`, `export_registry` | Current; no model VERIFIED for the planner |
| Model factory | `models_factory.get_model`, `build_specific_model`, attribution metadata | Current |
| Runtime fallback | `graph/runtime_fallback.py` wired into medical and logistics planners; `fallback_policy.decide` | Wired; inactive (no VERIFIED candidate); 19 tests |
| Retry budget | OD-4 `graph/retry_budget.py` (3 attempts, checkpointed ledger) | Unchanged |
| LangSmith | 0.8.18 pinned; five-condition gate; `redacting_client()` | **Defect found:** exception text bypassed redaction (doc 06) |
| Run reports | `callbacks.RunReportHandler` schema v2: trace id, workflow run id, provider, requested/actual model, response id, tokens + usage source, estimated cost + price provenance, TTFT, registry status, fallback flags | Complete for the brief's field list (doc 06) |
| Pricing | `pricing_registry.py` (dated records, verification label) | No prices configured |
| Judge | `independent_eval_v2` (reference judge, blind LLM-judge path, mock judge, guarded live mode) | Current |
| Agent / system evaluation | `test_final_eval_v1_scenarios.py` / `_security.py` + `master_eval_2026_12/summarize.py` | Current |
| Performance | `test_master_perf_benchmark_20261203.py` | No p90 |
| RAG | `final_eval_v1` corpus (101 chunks, 41 queries, frozen labels, precomputed MiniLM vectors); `run_rag_benchmark` (4 methods, k=3); `rag_method_comparison` (k=3/5) | No TF-IDF, no candidate recall beyond 5, no keyword diagnosis, no reranking stage |
| Runtime retrieval | `tools/kb_retrieval.py` (bm25 default; keyword; dense/hybrid only with a registered encoder, none ships) | Current |

No duplicate or conflicting implementation was found. The frozen benchmark and the runtime use the **same** BM25,
dense and RRF definitions; this sprint proves it (doc 02, 41/41 identical lists).

## Gaps closed in this sprint

| Gap | Change | Evidence |
|---|---|---|
| Keyword = 0 unexplained | Term-by-term diagnosis replaying the production rule | doc 02 |
| No TF-IDF, no deep candidate recall, no nDCG@5 | New ablation runner (6 first-stage methods, recall@5/10/20/50) | doc 02 |
| No reranking evaluation | Two-stage harness: oracle ceiling, bi-encoder rescoring diagnostic, cross-encoder hook + prepared scorer | doc 03 |
| Redaction bypass via `error` | `RedactingClient` (error → class name), identifier-only payload keys | doc 06 |
| No end-to-end redaction test | Real tracer + real SDK client, HTTP boundary captured offline, negative control | doc 06 |
| No p90 | Added to the mock benchmark | doc 10 |
| Travel fallback undecided | Decision recorded + guard test | doc 05 |

## Files changed by this sprint

| File | Change |
|---|---|
| `ai_service/src/agentic/tracing_config.py` | `redact_error`, `RedactingClient`, identifier-only keys, boundary docstring |
| `ai_service/test/agentic/test_master_perf_benchmark_20261203.py` | p90 added to the percentile helper (no assertion changed) |
| New: `ai_service/evaluation/final_engineering_completion_2026_12/` | `rag_ablation/run_ablation.py`, `rag_ablation/rerank_scores.py` (prepared, not run), results |
| New tests | `test_rag_ablation_20261204.py` (8), `test_redaction_boundary_20261204.py` (9), `test_final_completion_20261204.py` (3) |
| New: this evidence package | `docs/engineering/research/2026-12-final-engineering-completion/` |

Runtime retrieval, the graph, the API, the SSE contract, the frontend and the README are **unchanged**.
