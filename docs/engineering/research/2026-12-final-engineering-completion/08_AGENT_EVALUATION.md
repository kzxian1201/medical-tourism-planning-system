# 08 — Agent evaluation (2026-12-04)

**Evidence class:** INTEGRATION_TEST with **scripted agents (MOCK models)** through the **real** graph, guards, API and SSE. Network blocked. **No live model.**

**Sources:**
- `ai_service/test/agentic/test_final_eval_v1_scenarios.py`, `test_final_eval_v1_security.py`
- Results re-generated today: `final_engineering_completion_2026_12/results/agent_system_2026-12-03T165358Z.json` (the timestamp is UTC; it equals 2026-12-04 00:53 local)
- Coverage summary: `master_eval_summary_2026-12-04.json`

## What is real and what is substituted

| Real in these scenarios | Substituted |
|---|---|
| FastAPI app, LangGraph graph, every node, input and output guards, intent sovereignty, budget gate, HITL pauses, retry ledger, SSE translation, session registry, auth dependency | The planner/verifier LLM calls are scripted (`GOCARE_DEMO_MODE` scenario or monkeypatched agents). Tool selection and arguments are therefore **chosen by the script, not by a model** |

## Scenario inventory and results (16 agent scenarios, re-run today)

| Id | Scenario (title as recorded) | Outcome |
|---|---|---|
| AG-01 | Normal planning path | PASS |
| AG-02 | Missing required user information (origin city) | PASS |
| AG-03 | Unsupported / unavailable information (unpriced flight and hotel; no KB match) | PASS |
| AG-04 | Budget constraint violation and currency mismatch | PASS |
| AG-05 | Date inconsistency (treatment after return; malformed date) | PASS |
| AG-06 | Missing recovery evidence | PASS |
| AG-07 | User changes an explicit selection | PASS |
| AG-08-medical / -travel / -logistics | HITL interruption: free text at each pause never resumes | PASS ×3 |
| AG-09 | Resume after user confirmation | PASS |
| AG-10-one_transient / -three_transient / -terminal | Provider failure: one transient (recovers), three transient (fail closed), terminal (no retry) | PASS ×3 |
| AG-11 | Unsupported request and unsupported clinical question | PASS |
| AG-12 | Agent suggestions are not presented as verified facts | PASS |

16/16 PASS.

**Category coverage** (`summarize.py`): all **14** categories map to passing scenarios or tests (`coverage_gaps: []`):
normal, unanswerable, insufficient evidence, conflicting sources, invalid input, ambiguous intent, tool failure, provider timeout, rate limit, invalid structured output, retry exhaustion, fallback, streaming interruption, human approval.

**Brief coverage list:**

| Brief item | Covered by |
|---|---|
| Intent extraction / sovereignty | AG-12, AG-07, `test_E2E_04_*` |
| Clarification | AG-02 (missing origin city), `test_E2E_03_*` |
| Confirmation | AG-08-*, `test_E2E_07_*` |
| State transitions | HITL pause and resume scenarios |
| Evidence grounding | AG-03, AG-12; conflicting-source tests (`test_kb_record_beats_the_planner_text_and_a_disagreement_is_a_conflict`) |
| Tool selection | Scripted only (see limitations) |
| Tool failures | SYS-06, SYS-05 |
| Recovery | AG-06, AG-10 |
| Unsupported requests | AG-11, SYS-07 |
| Missing data | AG-02, AG-03, AG-06 |
| Safety boundaries | AG-11 (clinical question), SYS-07 (banned topic), clinical-boundary suites |
| Fallback | `test_runtime_fallback_*` |
| Streaming | SYS-11, department-token tests |

## Failure analysis

There are no failures in today's run. The one historical gap (AG-11, an unanswerable request answered) was fixed on 2026-12-01 by a runtime gate, with 51 tests.

**No scenario was added this sprint.** Every brief category already has a non-trivial scenario, and duplicates would inflate the count without new evidence.

## Limitations (what 16/16 does not prove)

- It proves gates, state, guards and contracts under scripted model behaviour. It does **not** prove that a real model selects the right tool, writes valid arguments, produces a valid structured plan, or plans well.
- **Not measurable offline:** tool-selection accuracy, tool-argument validity, tokens, cost per successful task.
- The live-model agent run is prepared (`test_live_bounded_v1_harness.py`) and owner-gated (doc 13).
