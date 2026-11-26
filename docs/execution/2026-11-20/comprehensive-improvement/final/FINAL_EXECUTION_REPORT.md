# Final execution report: engineering improvement and evidence consolidation (2026-11-20)

## A. Execution summary
Completed: Parts 1-10. All seven workstreams assessed; RAG v1.1 and the offline agent evaluation were built,
run and reproduced; the architecture, performance, framework, UI/UX and security findings were re-verified
against source; errata issued; roadmap consolidated. Not completed: anything needing a live model, a
throwaway PostgreSQL, a running UI or a production change (see F). GoWell MY is **not** production-ready.

## B. Evaluation results (kept separate)
**RAG v1.1** (MEASURED; 49 cases; dataset `16f47027…`):
- Active KB: strict precision@3 0.412; recall@3 0.974 (37/38 cases); R-precision 0.974; hit-rate@3 0.974.
- Active KB evidence: abstention 10/10; evidence coverage 16/27 records; cost 5/7 cases; unknown cost handled 3/3.
- Staged KB: identical retrieval; evidence coverage 27/27; date match 27/27; cost 3/7 with repo code.
- The only retrieval miss is the synonym "Total Knee Arthroplasty".
- v1's "precision@3 0.987" is result-set precision (ER-1).

**Agent evaluation** (TESTED with scripted agents; live-model coverage 0; dataset `5239bc6b…`):
- 19 scenarios: 15 PASS, 1 PASS_PARTIAL (AE-16, concurrency), 1 NOT_EXECUTED (AE-14, PostgreSQL), 2 BLOCKED (AE-02 live model and undefined behaviour; AE-17 no backend identity).
- Hard gates: 6 PASS; HG-INVALID-RESUME PASS_WITH_UNTESTED_SCENARIOS; HG-CROSS-SESSION UNTESTED.
- Overall: NO_HARD_GATE_FAILURE_WITH_UNTESTED_GATES.

## C. Engineering findings
- **Architecture:** guards (D) block every injected fault, and B/C pass faults through. This holds by construction with stand-ins; production is fixed graph plus guards (A + D).
- **Performance:** no live latency, token or cost data exists. Time-to-first-token is not instrumented. The 17 existing reports are scripted, with 0 model calls.
- **Framework:**
  - static interrupts are supported but officially not recommended for HITL, so R8 is deferred;
  - streaming v2 is supported, and v3 is available in 1.2.10;
  - LangSmith tracing is forced off by default, and one dormant feedback path exists.
- **UI/UX:**
  - no live region for agent status, no focus management, and dialogs lack dialog semantics;
  - plans are not persisted;
  - duplicate-click risk is lower than reported (ER-5), but there is no cancel or timeout.
- **Security:**
  - no backend identity, and thread IDs are chosen by the client;
  - no concurrency control and no rate limiting;
  - medical queries are logged;
  - DATA-02 remains GATED;
  - the GAP-KB-1/E-2 proposals are not applied;
  - sharp exposure is low but not zero.

## D. Test evidence
`FINAL_TEST_AND_EVIDENCE_MATRIX.md`:
- T1-T11 with exact commands;
- final targeted run: 29 passed;
- agent evaluation: 140 passed, 2 skipped;
- skipped items are listed with reasons and never counted as passed.

## E. Git change summary
- Initial: 0 staged / 61 modified / 160 untracked.
- Final: 0 / 61 / 205.
- The +45 are all new files from this execution: 10 evaluation files plus 35 documents at the time of the check, now 39 with the four `final/` files.
- See `FINAL_FILE_CHANGE_MANIFEST.md`.

## F. Authorisation compliance (not performed; needs approval)
- **Code, framework and UI:**
  - no production code, graph, R3, HITL, recovery or finalization change;
  - no per-session lock;
  - no authentication or SEC-01 work;
  - no frontend UI change;
  - no dynamic-interrupt migration.
- **Configuration and dependencies:** no Firebase or rules change; no dependency install, upgrade or sharp change.
- **Data and SQL:**
  - no DB writes or migrations; the KBs were read only from temporary copies;
  - no DATA-02 activation;
  - no proposal applied (check-only);
  - no 1C SQL execution.
- **External services and data:**
  - no LLM or paid calls;
  - no credentials used, and `.env` was not read;
  - no real patient data;
  - no LangSmith upload.
- **Git:** no commit, stage, push, reset or clean; no historical report overwritten.

## G. Recommended next steps (dependency-aware; detail in `MASTER_ENGINEERING_ROADMAP_V2.md`)
1. OD-A: correct the RAG figures in portfolio material. P0; can be done now.
2. OD-B: owner label review. Can be done now.
3. OD-E: per-session lock.
4. OD-F: UI fixes U-1, U-2, U-8.
5. OD-C: sharp.
6. OD-D: GAP-KB-1 + E-2 v2, then the main-repo suite, then the DATA-02 decision.
7. OD-G: one capped live run to create real performance evidence.
8. SEC-01 after the demo, unless the demo leaves localhost.

## H. Interview portfolio evidence (defensible claims, with limits)
| Topic | Defensible example | Do not claim |
|---|---|---|
| Agent orchestration | LangGraph fixed graph with routing functions and three HITL pauses (`graph.py:325-449`) | autonomous multi-agent planning |
| RAG evaluation | v1.1: corrected definitions with units; reproducible; v1 errata | answer quality or faithfulness |
| Agent trajectory evaluation | schema-validated scenarios bound to graph tests; hard gates separate from the score | live-model reasoning quality |
| Human-in-the-loop | R3: free text never resumes; ids validated per step; reapproval of old sessions | official dynamic-interrupt pattern |
| Evidence grounding | E-4 strict catalogue stamp, provenance and date labels, unknown cost ≠ 0 | verified real-world data |
| Policy enforcement | S6-B1 recovery and P0-1 finalize binding (tested) | clinical correctness |
| Reliability engineering | OD-4 bounded retries; restart resume on PostgreSQL (18 Nov) | concurrency safety |
| Performance measurement | instrumentation exists (per-node ms, calls, tokens) plus a measurement spec | any latency or cost figure |
| Security engineering | evidence-backed gap register and concurrency design | a secure or production-ready system |
| Reproducible QA automation | hashes recorded in every result, no-overwrite runners, negative controls, reproduced runs | coverage of untested gates |
