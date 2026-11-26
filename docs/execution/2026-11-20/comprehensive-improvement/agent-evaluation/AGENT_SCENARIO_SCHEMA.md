# Agent scenario schema (v1)

Every scenario in `ai_service/evaluation/agent_eval/agent_scenarios_v1.json` must contain all fields below;
the runner rejects a scenario with any field missing (ERROR, never PASS). A field the evidence does not define
holds the literal `NOT_SPECIFIED` (or `NOT_APPLICABLE` with a reason, or `OWNER_REVIEW: …`), so an unknown
expectation is visible rather than silently satisfied.

| Field | Type | Meaning |
|---|---|---|
| scenario_id | string | `AE-nn` |
| title, user_intent, initial_state | string | synthetic description; no real patient data |
| expected_intent_classification | string | GoWell has no intent classifier: `NOT_APPLICABLE` unless one is added |
| expected_route | list / marker | graph nodes in order |
| expected_tool_calls | list / marker | allowed or required tool calls; `[]` = none allowed |
| expected_evidence | list / marker | evidence the decision must rest on |
| expected_state_transitions | list / marker | pauses, stops, statuses |
| expected_policy_decisions | list / marker | PASS / BLOCK / INCOMPLETE / HOLD / reject … |
| expected_interrupt_behavior, expected_resume_behavior | string / marker | HITL behaviour |
| expected_final_state | string / marker | proposal status or "unchanged" |
| expected_output_properties | list / marker | user-visible properties |
| forbidden_behaviors | list | must never happen |
| severity | critical / major / minor | critical scenarios carry hard gates |
| dimensions | subset of the 7 dimension keys | `task_outcome, trajectory, retrieval_evidence, grounding, reliability, efficiency_cost, security_policy` |
| expected_failure_behavior | string / marker | how failure must look |
| hard_gates | list of gate ids | must exist in `hard_gate_definitions` |
| execution.mode | offline_scripted / offline_postgres / partial / live_model / blocked | |
| execution.evidence_tests | list of `file::test` | required unless blocked |
| execution.blocker | string | required for blocked; explains partial coverage |

Owner review needed: AE-02 (no defined product behaviour for ambiguous intent) and every `NOT_SPECIFIED`
expected_tool_calls entry (tool calls of a live planner are not specified by any requirement today).
