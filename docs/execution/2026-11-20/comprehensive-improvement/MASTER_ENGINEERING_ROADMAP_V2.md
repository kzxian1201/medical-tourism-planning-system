# Master engineering roadmap v2 (2026-11-20; target 30 Nov: interview-ready portfolio + reproducible concept demo)

Supersedes `engineering-validation/MASTER_ENGINEERING_ROADMAP.md` for sequencing; that file is kept as history.
Priorities do not authorise implementation.

## 1. Current verified status
Localhost concept demo; synthetic data; not production-ready. HEAD `045948d`, uncommitted work preserved.

## 2. Completed implementation (IMPLEMENTED, in the tree)
Fixed LangGraph workflow with three static HITL pauses; R3 decision validation; S6-B1 recovery check; P0-1
finalize binding and reapproval; OD-4 retry budget; W2-3 budget validation; E-2 Budget Lite; E-4 strict
catalogue; GAP-KB-1 record dates; tool allow-lists; run reports; Next.js 15.5.29.

## 3. Completed tests
Offline suites (last full run in the 20 Nov scratch clone: 1,814 passed, 15 skipped; not re-run in the main
repo in this execution); this execution: agent evaluation 140 passed / 2 skipped (PG),
12 new evaluation-tooling tests passed, 8 harness tests passed.

## 4. Reproducible evaluation evidence
| Evidence | Class | Location |
|---|---|---|
| RAG v1.1 (49 cases, 2 KBs, reproduced) | MEASURED | `ai_service/evaluation/rag_v1_1/results/` |
| Agent evaluation (19 scenarios, 8 hard gates) | TESTED (scripted) | `ai_service/evaluation/agent_eval/results/` |
| Architecture comparison (stand-ins) | MEASURED (stand-ins) | `ai_service/evaluation/agent_arch/results/` |

## 5-9. Findings by workstream
| Workstream | Key finding | Doc |
|---|---|---|
| RAG | strict P@3 0.412 (v1 "0.987" was result-set precision); recall@3 0.974; first discriminating miss = synonym (V11-KB-27) | `rag/` |
| Agent evaluation | 15 PASS, 1 PASS_PARTIAL (concurrency), 1 NOT_EXECUTED (PG), 2 BLOCKED (live model; identity); HG-CROSS-SESSION UNTESTED | `agent-evaluation/` |
| Architecture | guards (D) block every injected fault; B/C pass faults through; production = A + D | `architecture/` |
| Performance | no live latency/token/cost data; TTFT not instrumented | `performance/` |
| Security | no backend identity, client thread ids, no concurrency control | `security/` |
| UI/UX | no live region, no focus management, dialogs unlabelled, plans not persisted; duplicate-click risk lower than reported (ER-5) | `ui-ux/` |
| Framework | static interrupts supported but not recommended; v2 streaming supported; LangSmith off by default, one dormant feedback path | `framework/` |

## Contradictions resolved (explicit, see `00_ERRATA_AND_SUPERSESSION.md`)
ER-1..ER-3 RAG metric labels; ER-4 D by construction; ER-5 duplicate-click; ER-6 one live region exists;
ER-7 LangSmith import; ER-8 v3 availability. No contradiction found between security assessments and backend
code, or between installed versions and the framework docs used.

## 10. Outstanding limitations
No live-model evidence of any kind; scripted agents only; developer-authored labels; small curated corpus;
PostgreSQL paths not re-run today; no usability evidence.

## 11-12. Recommended order with acceptance criteria
| # | Item | Pri | Class | Bucket | Depends on | Acceptance |
|---|---|---|---|---|---|---|
| 1 | Correct RAG figures in portfolio material (cite v1.1; ER-1) | P0 | docs | NOW | — | no "precision@3 0.987" without its definition |
| 2 | Owner review of RAG v1.1 and agent scenario labels (incl. AE-02 behaviour) | P1 | review | NOW | — | `manual_review_status` updated by owner |
| 3 | Per-session lock + idempotency (design ready) | P1 | prod change | OWNER DECISION | — | concurrency acceptance tests |
| 4 | UI P1 fixes U-1..U-5, U-8 | P1 | prod change | OWNER DECISION | — | backlog criteria |
| 5 | sharp decision | P1 | config | OWNER DECISION | — | `npm audit` clean or risk accepted |
| 6 | Apply GAP-KB-1 + E-2 v2 → main-repo full suite → DATA-02 decision | P1 | prod change | OWNER DECISION | — | DATA-02 gates G4-G7 |
| 7 | E-1 live smoke with run reports (fills performance + live coverage) | P1 | live run | BLOCKED (credentials, cost) | — | measured P50/P95, tokens |
| 8 | SEC-01 identity + owner-keyed threads | P0 for production / P2 for demo | prod change | OWNER DECISION | Firebase Admin | AE-17 PASS |
| 9 | RAG dataset v2 (synonyms, graded relevance) | P2 | eval | NEXT | 2 | owner-reviewed labels |
| 10 | Browser E2E via `webapp-testing` to finalize + reload | P2 | eval | NEXT (install needs approval) | 4 (U-8) | scripted run passes |
| 11 | langgraph ≥ 1.2.14 in a scratch clone | P2 | upgrade | NEXT (approval) | — | full + PG suites green |
| 12 | Wave-0 1C SQL revision | P2 | SQL | OWNER DECISION | SEC-01 for keying | static review passes |
| 13 | R8 dynamic `interrupt()` migration | P3 | prod change | DEFERRED | 3, R3 suites | invariants preserved |
| 14 | LangSmith / Deep Agents | P3 | — | DEFERRED | privacy decision | — |

## Dependency graph
```
[1 docs] ──► portfolio
[2 label review] ──► [9 RAG v2]
[6 GAP-KB-1 + E-2 v2] ──► main-repo full suite ──► DATA-02 activation decision
[8 SEC-01] ──► owner-keyed threads ──► AE-17 executable ──► [12 1C keying F8]
[3 lock] ──► AE-16 full ──► (later) [13 R8]
[4 U-8 persistence] ──► [10 browser E2E finalize+reload]
[7 E-1 credentials+cost] ──► performance baseline ──► optimisation backlog O-4..O-11
Independent now: 1, 2 · Blocked by auth: AE-17, 12 · by DB readiness: DATA-02 · by real model: 7, AE-02, O-* · by owner: 3-6, 8, 10-13
```

## 13. Owner decisions required
See `final/FINAL_OWNER_DECISIONS_REQUIRED.md`.

## 14. Explicitly deferred
R8 migration, LangSmith, Deep Agents, UI UX Pro Max, dense/hybrid retrieval, reranking, fine-tuning, caching of user data.

## 15. Interview-ready evidence candidates
See `final/FINAL_EXECUTION_REPORT.md` §H.
