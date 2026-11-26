# Executive summary — GoWell MY v1.0 (23 Nov 2026)

GoWell MY (formerly GoCare) is a Malaysia-centric, evidence-aware medical travel planning prototype: a LangGraph multi-agent planner with human approval at each step, a deterministic synthetic demo mode, and Firebase-token authentication with per-user session ownership. **It is an interview-ready portfolio/demo, not a production system.**

Executor self-assessment; not independently reviewed.

## Results of the 23 Nov programme

| Area | Outcome |
|---|---|
| Baseline | 205 uncommitted entries preserved; 15 backups verified; HEAD `045948d` |
| Regression | 2245 backend tests (2228 pass, 2 known boundary failures, 15 PostgreSQL skips), **0 changed outcomes** vs the pre-change baseline; frontend 313/313; types and contract clean |
| Authentication (offline) | Auth, isolation and concurrency suites 128/128; mutation controls NC-3 and NC-6 detected (21 and 8 failing tests) |
| Data governance | **0 permissioned provider-level records**; the only qualifying real data is MOH "Hospital Beds by State and Hospital Type" (data.gov.my, CC BY 4.0), 68-row 2024 slice with full provenance |
| Scenario | Executor assessment, pending owner review (OD-12 / ND-4): A (inter-state residents) meets the threshold for aggregate context only, 73.3 %; B (international visitors) does not, 46.7 % (no reuse permission for entry rules) |
| RAG method evaluation | Synthetic 52-record corpus, 98 labelled queries, 6 methods: every ranked method beats the production exact-match tool on recall@3 (0.87–0.89 vs 0.38, p < 0.0001), **no winner among them** (H1 vs S1 p = 0.5); the production tool is much safer on no-answer queries (abstains 14/17 vs 0–5/17) |
| Agent Evaluation v2 | 40 scenarios by layer: L1 30 PASS / 2 partial / 1 not executed / 2 blocked; L2 2 / 1 / 0 / 1; L3 1 blocked; **0 FAIL**; v1.1's AE-17 KNOWN_FAIL is now PASS in v2 (v1.1 unchanged) |
| System integration | Backend API integration 333/333 and frontend 313/313 offline; **browser E2E BLOCKED** (B3 on hold) |

## What this does not show

Real-world retrieval or answer quality; live model behaviour, cost or latency; the browser journey after the auth cutover; production security.

## Owner actions that change the picture

1. B3 remains BLOCKED (OD-07) pending explicit owner approval and satisfaction of all prerequisites in the B3 readiness assessment (`REPRODUCIBLE_SETUP_AND_DEMO_GUIDE.md` §5, and `CONSOLIDATED_EXECUTION_REPORT_2026-11-23.md` §G, which is stored outside the repository in `E:/Utar/Degree/Y3/FYP/FYP 2/v1.0-evidence-20261123/`). It is the only test of the real frontend–backend join.
2. Clarify the FYP data-use statement, the `LICENSE` holder and the doctor records.
3. Review a sample of the RAG v2 and Agent v2 labels.

Details: `FINAL_ENGINEERING_ACCEPTANCE_REPORT.md`; decisions: `OWNER_DECISION_REGISTER.md`.
