# Final execution report, 2026-11-20

Not a claim of production readiness. Index of artifacts: `EXECUTION_INDEX.md`.

## A. Summary
Changed: Next.js 15.5.3 → 15.5.29 (`frontend/package.json`, `frontend/package-lock.json`); new isolated
evaluation assets (RAG dataset, runner, baselines; agent-architecture harness, tests, results); eight execution
documents. Verified (no change): backend auth/ownership, GAP-KB-1/E-2/DATA-02 readiness, Wave-0 1C SQL.
Unresolved: sharp advisories, backend authentication, DATA-02 activation, 1C revision, live-model evaluation.

## B. Pre-flight and baseline
2.1 GB free of 15.7 GB; the previous session's localhost-bound dev server tree (13036 → 31940 → 8868 →
16720) was stopped before the upgrade (it ran from the files being replaced); backend 127.0.0.1:8000
untouched. Baseline unchanged from 19 Nov (details: `BASELINE_REPORT_2026-11-20.md`).

## C. Next.js security — COMPLETED
15.5.29 = latest stable 15.5.x; 0 advisories on it; 10 lockfile entries changed (all Next's own packages).
Tests 281/281, `tsc` exit 0, lint clean, `npm run build` exit 0 (11/11 pages). Addressed (affected 15.5.3):
GHSA-p293-qw3h-jr36 (Windows RCE, conditional-applicable), GHSA-2xp9-vwfh-vxw4, GHSA-2464-fhr4-w9xw and the
image-optimiser DoS / SSRF items. **Open:** sharp 0.34.4 has three high advisories (fixed 0.35.0-0.35.5);
sharp upgrade or `images.unoptimized: true` needs a decision. Rollback: `backup/gowellmy-exec-20261120/`.

## D. Backend authentication / ownership — VERIFIED (read-only)
No token verification; client `user_id`; `thread_id = session_id`; no ownership check; Firestore rules do not
cover checkpoints. Findings AUTH-01..06 (P0: AUTH-01, AUTH-02). Concept demo acceptable only on localhost
with synthetic data; production blocker.

## E-F. Knowledge base and DATA-02
GAP-KB-1: test-helper defect (`str(None)` → `'None'`); 2-line amendment keeps the accepted guarantee
(26/26 on both KBs). E-2: all five seed `cost_unit` values are single-purchase units and match the
registrar's where both exist; patch **v2** adds a `cost_unit` allow-list (24 isolated tests; control
5 failed as expected). Full suite in the scratch clone: 1,814 passed / 15 skipped for both the activation
scenario and the inertness check. DATA-02: **READY FOR OWNER REVIEW**, activation GATED.

## G. Wave-0 1C — PROPOSED
F1 (cap columns unbounded) and F2 (success evidence incomplete) medium; F3-F5 low; F8 ledger key must follow
SEC-01; F10 rollback data loss. Amended SQL in `WAVE0_1C_STATIC_REVIEW.md`; not executed.

## H. RAG benchmark — COMPLETED (deterministic)
30 cases, dataset `b7a9654fbd9fdd50…`. Retrieval identical across KBs (recall@3 1.0, precision@3 0.987,
MRR 1.0, nDCG@3 1.0, abstention 4/4, clarification 2/2). Provenance 16/27 → 27/27 and date status
1/27 → 27/27 with the staged KB; cost behaviour 5/7 (active) / 3/7 (staged, repo code) / 7/7 (staged + E-2
v2). Answer metrics NOT RUN.

## I. Agent architectures — COMPLETED with policy stand-ins
D (hybrid) kept 0 invented prices, 0 status upgrades, 0 unsafe actions and 0 repeated searches under all
seven policies; B and C passed faults through (24 / 24 / 30 cases); C's cap stopped runaway loops. Live-model
comparison NOT RUN.

## J. LangSmith
Not installed or contacted. Traces carry run_id / parent_run_id / name / run_type / inputs / outputs /
latency; missing: model metadata, token counts, timestamps, feedback schema.

## K. Regression
| Scope | Command | Result |
|---|---|---|
| Main repo, backend | `GOCARE_RUN_REPORTS=0 python -m pytest -q` | 1,798 passed, 15 skipped (PostgreSQL opt-in), 0 failed (1,813 collected) |
| Main repo, frontend | `node --import ./test/support/register.mjs --test "test/*.test.mjs"` | 281/281 |
| Main repo, TypeScript / lint / build | `npx tsc --noEmit -p .`; `npx next lint`; `npm run build` | exit 0 / clean / exit 0, 11 pages |
| Main repo, harness tests | included above (`test_agent_arch_harness.py`, 8) | 8 passed |
| Scratch clone (not the repo) | full suite, activation scenario and inertness check | 1,814 passed, 15 skipped each |
| Benchmarks | `run_rag_eval.py` ×3; `harness.py` ×1 | results files in `ai_service/evaluation/*/results/` |
| Not run | PostgreSQL suites (no disposable DB today), B3 browser tests, live model, Firestore emulator | — |

## L. Files
Tracked: `frontend/package.json`, `frontend/package-lock.json`. New: `docs/execution/2026-11-20/` (9 files),
`ai_service/evaluation/rag_v1/` (dataset, runner, 3 results), `ai_service/evaluation/agent_arch/` (harness,
1 result), `ai_service/test/agentic/test_agent_arch_harness.py`. Outside the repo:
`backup/gowellmy-exec-20261120/`, `kb-staging/proposals-20261120/`.

## M. Integrity
Active KB and staged KB unchanged; no database written; Firebase and `firestore.rules` untouched; no SQL or
migration executed; no skills, LangSmith or unrelated packages installed; production agent, R3, HITL,
recovery and finalization code unchanged (`main.py`, `graph.py`, `calculate_budget_tool.py` identical to the
backup); only processes started by the previous Claude session were stopped; no user files deleted.

## N. Remaining risks (ranked)
1. P0 backend authentication / ownership (AUTH-01, AUTH-02) — SEC-01 implementation decision.
2. High: sharp 0.34.4 advisories behind `/_next/image` — upgrade or disable optimisation.
3. P1: active KB still registrar-written (DATA-02 gated).
4. P1: no live-model evidence for routing, invention or loop behaviour.
5. Medium: 1C cap and success-evidence constraints (F1, F2) before 1D.
6. Low: M-1 open SQLite connections in E-2 (Windows file locks reproduced by the benchmark).

## O. Next plan
Safe to continue: owner review of today's documents; manual review of the 30 RAG cases. Requires decision:
apply GAP-KB-1 amendment + E-2 v2 → main-repo full suite → DATA-02 activation; sharp; 1C revision → 1D on a
disposable PostgreSQL; SEC-01 implementation. Blocked: 1E (OD-4), 1F (Decision C). Deferred: LangSmith,
skills, UI/UX Pro Max, Deep Agents.

## P. 30 November readiness
Engineering and security evidence: strong for an offline prototype (patched framework, reproducible
benchmarks with hashes, architecture comparison with negative controls). Retrieval quality: measured but
near ceiling on a small corpus. Agent comparison: design-level evidence, no model evidence. Demo: works
offline in demo mode; restart the frontend with `npm run dev -- --hostname 127.0.0.1`. Not production-ready.

## Q. Owner decisions still required
1. sharp ≥ 0.35.5 (or `images.unoptimized: true`).
2. Apply the GAP-KB-1 amendment and E-2 v2 to the repository.
3. DATA-02 activation (after 2 and a main-repo full suite).
4. Wave-0 1C revision (F1-F2, optional F3-F5) and approval.
5. SEC-01 implementation authorisation (library, credential).
6. Live-model evaluation authorisation (E-1 / Phase 6 with a real model).
7. Owner review of the 30 RAG ground-truth cases.
