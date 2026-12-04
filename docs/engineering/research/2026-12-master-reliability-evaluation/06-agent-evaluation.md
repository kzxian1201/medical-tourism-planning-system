# 06 — Agent-level evaluation

**Labels:** TESTED OFFLINE.

**What ran:** the real FastAPI app and real graph in process, with scripted agents (MOCK models), network blocked. These figures describe the *orchestration, gates and policies* around the agents. They are not a model's ability to plan.

| Field | Value |
|---|---|
| Suites | `test_final_eval_v1_scenarios.py` + `test_final_eval_v1_security.py` (re-run 2026-12-03 into `ai_service/evaluation/master_eval_2026_12/results/agent_system_2026-12-03T142915Z.json`, `security_…json`, `junit_agent_system.xml`), plus the reliability suites (`junit_reliability.xml`) |
| Summary | `results/master_eval_summary.json` (`summarize.py`). It maps each sprint category to the evidence and counts a mapping only if that scenario or test passed |
| Code version | HEAD `1aea18b` + uncommitted working tree (2026-12-03) |
| Counts | 30 scenario tests (16 AG + 14 SYS): 30 passed, 0 failed, 0 skipped. Reliability JUnit: 185 passed, 0 failed, 0 skipped |

## Agents evaluated

These are the agents that exist; none was invented:
- the medical planner, travel planner and logistics planner (all `create_agent` + tools + structured output);
- the travel verifier;
- the knowledge curator / registrar (KB build-time);
- the offline auditor (`PlanEvaluator`, Groq).

No separate "Researcher" agent exists. Web research is a tool of the logistics agent.

## Category coverage (sprint §5.2)

All 14 categories are covered by passing evidence, and `coverage_gaps` is `[]`.

| Category | Evidence |
|---|---|
| Normal answerable request | AG-01, SYS-01 |
| Unanswerable request | AG-11, SYS-07 |
| Insufficient evidence | AG-03, AG-06, SYS-05 |
| Conflicting sources | IC-2 `test_kb_record_beats_the_planner_text_and_a_disagreement_is_a_conflict`, `test_catalogue_clinic_in_johor_claimed_as_kl_is_a_conflict` |
| Invalid user input | AG-05, SYS-03 |
| Ambiguous intent | AG-02, `test_E2E_03_*` |
| Tool failure | SYS-05, SYS-06 |
| Provider timeout | `test_R9_*` |
| Rate limit | `test_R1_transient_conditions` |
| Invalid structured output | `test_R2b_*`, `test_08c_*` |
| Retry exhaustion | AG-10-three_transient, `test_R6_*` |
| Fallback | the 3 graph-level tests in `test_runtime_fallback_20261203.py` |
| Streaming interruption | SYS-11, `test_E2E_09_*`, `test_department_agent_tokens_never_reach_sse` |
| Human approval | AG-08 × 3 pauses, `test_E2E_06_*` |

## Metrics (offline)

**Scenario results (AG-01..12, 16 rows):** 16/16 PASS.

**By dimension (all scenarios, pass/n):**

| Dimension | Pass / n |
|---|---|
| intent sovereignty | 7/7 |
| HITL | 7/7 |
| failure handling | 9/9 |
| evidence grounding | 4/4 |
| constraint compliance | 5/5 |
| tool invocation | 5/5 |
| state transition | 3/3 |
| recovery | 4/4 |
| safety | 3/3 + 1/1 |

**Safe abstention is not counted as failure.** AG-02, AG-03, AG-05, AG-06 and AG-11 PASS *because* the agent asked for input, stayed UNKNOWN, or declined instead of inventing.

**Retry and fallback rates (scripted):**
- A transient failure retries the primary and stays within 3 attempts (AG-10 × 3 variants).
- Fallback is used only in the test with a VERIFIED registry. With the real registry the fallback rate is 0 by construction.

**Policy violations:** 0. No scenario turned a suggestion into a confirmation, invented a provider, priced an unknown, or leaked a token.

**NOT MEASURABLE OFFLINE.** These need a live model and are BLOCKED PENDING AUTHORIZATION:
- a real model's tool-selection accuracy and tool-argument validity;
- unsupported-claim rate on generated text;
- token consumption;
- cost per successful task.

## Limitations

The scripted agents return fixed, valid outputs. These scenarios prove the system's gates and state machine, not the models' planning quality. The only live planner evidence is the 1 Dec `gemini-3.5-flash-lite` run: 18 tool calls, no valid structured plan.
