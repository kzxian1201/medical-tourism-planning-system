# Final engineering acceptance report — GoWell MY v1.0

2026-11-23. Branch `overhaul/2026-11`, HEAD `045948d58f3f1e7f8ed00691c3f33bd38402a20e` plus uncommitted work (D-6; nothing committed or pushed). Executor self-assessment; **not independently reviewed** (AUTH-OD-18).

> GoWell MY v1.0 is an interview-ready, reproducible engineering portfolio/demo with documented implementation, offline evaluation evidence, data provenance limitations and known production-readiness gaps.

## 1. Executive summary

The offline portfolio package is complete and evidenced. The live browser demo after the authentication cutover is **not verified**, because B3 is on hold (OD-07). No production-readiness claim is made.

## 2. Delivered capabilities (implemented before this programme; re-verified offline today)

Multi-agent medical travel planning graph with HITL pauses (medical → travel → logistics → finalize), deterministic demo mode with a labelled synthetic scenario, recovery-date checks, budget handling where unknown stays unknown, KB provenance stamping, Firebase-token authentication with session ownership and a run-owned lock. **New in this programme:** Agent Evaluation v2, RAG method evaluation v2, a permissioned real-data slice with a provenance manifest, and the governance and portfolio documentation.

## 3. Acceptance matrix

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Baseline reconciled; work preserved | **PASS** | Manifest §1–4; backups verified |
| 2 | Owner Decision Register recorded, holds respected | **PASS** | `OWNER_DECISION_REGISTER.md` |
| 3 | Authentication and session security (offline) | **PASS WITH LIMITATIONS** | 128/128 auth suites; NC-3 and NC-6 detected; AT-52 b gap; no revocation |
| 4 | Data governance audit | **PASS** | 0 permissioned provider records; 1 CC BY slice |
| 5 | Business scenario assessed | **PASS WITH LIMITATIONS** | Executor assessment, pending owner review (OD-12 / ND-4): A meets the threshold for aggregate context only (73.3 %); B does not (46.7 %) |
| 6 | RAG method evaluation | **PASS WITH LIMITATIONS** | Synthetic corpus; no winner among ranked methods; dense/rerank NOT EXECUTED |
| 7 | Agent Evaluation v2 | **PASS WITH LIMITATIONS** | 40 scenarios, 0 FAIL; L3 BLOCKED |
| 8 | System integration (offline) | **PASS** | Backend 333/333, frontend 313/313, schema in sync |
| 9 | Browser E2E (B3) | **BLOCKED** | OD-07 hold |
| 10 | Regression | **PASS** | 2245 tests, 0 changed outcomes vs baseline; the 2 known boundary failures unchanged |
| 11 | Live evaluation | **BLOCKED** | OD-08, OD-19 |
| 12 | Production readiness | **NOT APPLICABLE / NOT CLAIMED** | Risk register §3 |
| 13 | Portfolio documentation (13 documents) | **PASS** | This folder |

**30 November criteria:** the portfolio and offline evidence criteria are **met with limitations**. The live demo criterion is **not met**: the browser journey on the current code is unverified until B3 runs or the owner accepts presenting the offline evidence instead.

## 4. Test evidence summary (separate workstreams, never pooled)

| Workstream | Command | Result |
|---|---|---|
| Backend regression (post) | OEB-1 `run.py post 6` | 2245: 2228 pass, 2 known fail, 15 skip |
| Backend SIT | `run.py sit 1 <11 files>` | 333 / 333 |
| Frontend | `node --import ./test/support/register.mjs --test "test/*.test.mjs"` | 313 / 313 |
| Type check / contract | `tsc --noEmit -p tsconfig.json`; `gen_frontend_types.py --check` | exit 0 / exit 0 |
| New tooling tests | `run.py newtests_final 1 <6 files>` | 46 / 46 |
| Agent Evaluation v2 | `run_agent_eval_v2.py` | 371 bound cases: 369 pass, 2 skip; verdicts L1 30/2/0/1/2, L2 2/1/0/0/1, L3 0/0/0/0/1 (PASS/PARTIAL/FAIL/NOT_EXECUTED/BLOCKED) |
| RAG method v2 | `run_rag_method_eval_v2.py` | H1 R@3 0.892, S1 0.874, R0 0.380 (81 cases); 3 identical repeats |
| Negative controls | NC-3, NC-6 re-run | 21/54 and 8/18 tests fail, as intended |

## 5. Environment

Windows 11; Python 3.11.9 (`.venv`); Node 22.14.0; Next 15.5.29; TypeScript 6.0.3; pytest 8.4.1; SQLite 3.45.1. Free RAM 3.10–3.47 GB at batch starts (the gate waited when it was below 3.1 GB).

## 6. Changed-file inventory (all new; sha256 prefix and size in bytes)

| sha256 (16) | Bytes | File |
|---|---|---|
| `23d00f9ec2e6ecf6` | 65410 | ai_service/evaluation/agent_eval/agent_scenarios_v2.json |
| `d649feb74981a047` | 17643 | ai_service/evaluation/agent_eval/build_scenarios_v2.py |
| `3379d01ba0b3c704` | 8838 | ai_service/evaluation/agent_eval/run_agent_eval_v2.py |
| `969b21ccf1f8499f` | 51576 | ai_service/evaluation/agent_eval/results/agent_eval_v2_2026-11-23_offline.json (authoritative) |
| `72a448af523eb440` | 51576 | …/results/agent_eval_v2_2026-11-23_attempt2_repo-cwd_env-opened.json |
| `10134b3dad60b429` | 51007 | …/results/agent_eval_v2_2026-11-23_attempt3_wrapper-defect.json |
| `8623f78b223c33f9` | 13598 | ai_service/evaluation/rag_method_v2/build_corpus_v2.py |
| `76b5769371bb9194` | 10976 | ai_service/evaluation/rag_method_v2/build_queries_v2.py |
| `4fd16b342c51778d` | 36392 | ai_service/evaluation/rag_method_v2/corpus_v2.json |
| `70707f65398865a0` | 28412 | ai_service/evaluation/rag_method_v2/queries_v2.json |
| `ad5ba981ea2401ce` | 18480 | ai_service/evaluation/rag_method_v2/run_rag_method_eval_v2.py |
| `3ea9416eee5d4cda` | 267410 | ai_service/evaluation/rag_method_v2/results/rag_method_v2_2026-11-23_synthetic.json |
| `65fc1fe9820852c1` | 7723 | ai_service/evaluation/data_provenance_v1/build_provenance_v1.py |
| `25a486325d14aafe` | 3400 | ai_service/evaluation/data_provenance_v1/PROVENANCE_MANIFEST.json |
| `f19677716f11249e` | 22062 | ai_service/evaluation/data_provenance_v1/normalised_hospital_beds_2024.json |
| `97cb4cd999b52572` | 325576 | ai_service/evaluation/data_provenance_v1/raw/hospital_beds.csv (CC BY 4.0, MOH via data.gov.my) |
| `5a75843b707ce687` | 486 | ai_service/evaluation/data_provenance_v1/raw/licence_statement_excerpt.txt |
| `d753790a6cd45b19` | 953 | ai_service/evaluation/data_provenance_v1/README.md (attribution) |
| `4fc798f7e981ff71` | 6017 | ai_service/test/agentic/test_rag_method_eval_v2.py |
| `bdcdd0d79445cf78` | 3440 | ai_service/test/agentic/test_agent_eval_v2.py |
| `aab0b27da541a0e7` | 2430 | ai_service/test/agentic/test_data_provenance_v1.py |
| — | — | docs/execution/2026-11-23/v1.0-portfolio/*.md (13 documents) |

**Source changes to production code: none.** Relevant unchanged hashes: Active KB `0784932f…`; staged DATA-02 `0acc8ef5…`; RAG v1.2 dataset `6ec9901f…`; Agent v1 `5239bc6b…`, v1.1 `bfe7ebac…`.

## 7. Backups

16 backups carry a manifest: 15 verify; `gocare-p1-20261115-101721` is not applicable (its manifest hashes the 15 Nov working tree, not the backup contents; artifact section 6/6 OK). Final auth backup and B2 rollback untouched. No new backup was made, because the programme only added files (rollback = delete them).

## 8. Blocked and not executed

B3 browser E2E (OD-07); Firestore/Firebase writes; live model evaluation, tokens, cost and agent latency (OD-19); dense embeddings and reranking (new dependency); PostgreSQL restart tests AE-14 and the 15 opt-in skips (no disposable database authorised); deletion (AE-26, Wave 4); prompt-injection fault model (AE-31); `next build`; DATA-02 activation; frontend seed cleanup (OD-17).

## 9. Production-readiness limitations

In-memory single-process sessions and checkpoints; no revocation check; no rate or size limits; public API docs; no deletion; no hosting or TLS; tests isolated by configuration only; LLM-rewritten KB with no permissioned provider data; same-author tests and evaluations; no independent security review. See `KNOWN_LIMITATIONS_AND_RISK_REGISTER.md`.
