# Final test and evidence matrix (this execution)

| # | Command | Outcome | Notes |
|---|---|---|---|
| T1 | `python -m pytest -q ai_service/test/agentic/test_rag_eval_v1_1_metrics.py ai_service/test/agentic/test_agent_arch_harness.py` | 14 passed | first run after writing the RAG tests |
| T2 | `python ai_service/evaluation/rag_v1_1/build_dataset_v1_1.py` | 49 cases, `16f47027…` | |
| T3 | `run_rag_eval_v1_1.py --db <active>` / `--db <staged>` | 2 result files | metrics in `rag/RAG_EVALUATION_RESULTS_V1_1.md` |
| T4 | v1.1 re-run on the active KB into the scratchpad, compared | summary, rows and failed list identical (latency excluded) | reproducibility |
| T5 | `python ai_service/evaluation/agent_eval/run_agent_eval.py --out …` | 140 passed, 2 skipped (PostgreSQL opt-in) in one pytest process; 15 PASS, 1 PASS_PARTIAL, 1 NOT_EXECUTED, 2 BLOCKED | the run before the gate fix was discarded |
| T6 | `pytest test_agent_eval_runner.py test_rag_eval_v1_1_metrics.py` | 12 passed | |
| T7 | `pytest test_rag_eval_v1_1_metrics.py test_agent_eval_runner.py test_agent_arch_harness.py test_pytest_collection_config.py` | 29 passed (88 s) | final; the collection contract still holds with the new test files |
| T8 | `git apply --check` of both kb-staging proposals | both apply cleanly → not applied | check only |
| T9 | backup manifests | exec 31/31 OK; 18 Nov 195/195 OK | |
| T10 | result-file hash check | RAG ×2 and agent: dataset, code, test-file hashes equal current files | |
| T11 | secret-pattern scan of new artifacts | 0 hits | API key, private key, email, password patterns |

## Skipped / not run (never counted as passed)
| Item | Reason |
|---|---|
| Full offline suite in the main repo | not needed for an evaluation-only change; memory 2.4-3.1 GB; targeted tests chosen |
| PostgreSQL suites (DB-01, AE-14) | no throwaway database URI configured; skipped by the tests themselves |
| Browser E2E | no dev server started (process rule); owner-run B3 only |
| Live-model evaluation, latency, tokens, cost | not authorised |
| Frontend build / tests | no frontend change |
| Accessibility tooling (axe, screen reader) | requires a running UI |
