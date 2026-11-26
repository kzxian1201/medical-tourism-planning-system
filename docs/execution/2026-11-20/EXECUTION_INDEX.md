# Execution index, 2026-11-20

Source revision for every artifact: branch `overhaul/2026-11`, HEAD `045948d`, uncommitted working tree
(D-6). Active KB `0784932f63534f09…`; staged KB `0acc8ef5f80833c7…`; dataset `rag_eval_dataset_v1.json`
v1.0.0 sha256 `b7a9654fbd9fdd50…`; seed corpus (5 curated files concatenated) `21e3f17cf7aabd6a…`.

| # | Artifact | Location | Status | Depends on | Feeds | Limitations |
|---|---|---|---|---|---|---|
| 0 | Baseline report | `docs/execution/2026-11-20/BASELINE_REPORT_2026-11-20.md` | VERIFIED | — | all | — |
| 0b | Execution backup (package files, migrations, today's artifacts) | `backup/gowellmy-exec-20261120/` | VERIFIED (manifest) | 0 | rollback | not a full working-tree backup (see `gowellmy-preserve-20261118-1358`) |
| 1 | Next.js remediation report + dependency diff | `NEXTJS_SECURITY_REMEDIATION_REPORT.md`; `frontend/package.json`, `frontend/package-lock.json` | COMPLETED | 0 | 7 | sharp 0.34.4 advisories open |
| 2 | Backend auth / session ownership assessment | `BACKEND_AUTH_SESSION_OWNERSHIP_ASSESSMENT.md` | VERIFIED (read-only) | 0 | SEC-01, 4 | — |
| 3 | GAP-KB-1 / E-2 / DATA-02 readiness | `DATA02_ACTIVATION_READINESS_ASSESSMENT.md`; proposals `kb-staging/proposals-20261120/` (SHA256SUMS) | PROPOSED / READY FOR OWNER REVIEW (activation GATED) | 0 | 5 | scratch-clone evidence only |
| 4 | Wave-0 1C static review | `WAVE0_1C_STATIC_REVIEW.md` | PROPOSED | 2 | 1D | SQL not executed |
| 5 | RAG dataset, runner, protocol, baseline | `ai_service/evaluation/rag_v1/` (dataset, `run_rag_eval.py`, `results/` ×3); `RAG_EVALUATION_PROTOCOL_AND_BASELINE.md` | COMPLETED (answer metrics NOT RUN) | 3 | 6 | developer-authored, owner review pending; near-ceiling retrieval |
| 6 | Agent architecture harness, tests, results, report | `ai_service/evaluation/agent_arch/` (harness, `results/`); `ai_service/test/agentic/test_agent_arch_harness.py`; `AGENT_ARCHITECTURE_COMPARISON_AND_EVALUATION.md` | COMPLETED (policy stand-ins; live model NOT RUN) | 5 | 8 | not a model evaluation |
| 7-8 | Final regression and execution report | `FINAL_EXECUTION_REPORT_2026-11-20.md` | COMPLETED | 1-6 | owner review | — |
