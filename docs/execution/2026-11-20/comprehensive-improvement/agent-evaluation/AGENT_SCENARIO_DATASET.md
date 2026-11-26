# Agent scenario dataset v1

File: `ai_service/evaluation/agent_eval/agent_scenarios_v1.json`, sha256 `5239bc6b8a05b107…`, 19 scenarios, synthetic.
Expected behaviour is derived from accepted requirements and the tests that encode them; nothing is inferred
from a desired outcome.

| ID | Scenario | Severity | Mode | Requirement source | Bound tests (files) |
|---|---|---|---|---|---|
| AE-01 | Normal journey to finalized plan | critical | offline_scripted | E-5a, P0-1 | e5a_workflow, graph_flow |
| AE-02 | Ambiguous intent | major | blocked | none defined (owner review) | — |
| AE-03 | Refused request | critical | offline_scripted | input guard | graph_flow |
| AE-04 | Missing travel information | major | offline_scripted | travel missing-details, W2-3 | graph_flow, e5a, w2_3 |
| AE-05 | Invalid budget | major | offline_scripted | W2-3 | w2_3_budget_validation |
| AE-06 | Tool outside allow-list | critical | offline_scripted | tool permissions | agent_tool_permissions |
| AE-07 | Record not in KB | critical | offline_scripted | E-4 strict catalogue | e4_medical_catalogue |
| AE-08 | Transient provider failure | major | offline_scripted | OD-4 | od4_retry_budget |
| AE-09 | Deterministic failure | major | offline_scripted | OD-4, OD-3 | od4_retry_budget |
| AE-10 | Over budget | major | offline_scripted | budget stop | graph_flow, r3 |
| AE-11 | Recovery conflict / missing evidence | critical | offline_scripted | S6-B1 | s6b1_recovery_check, e5a |
| AE-12 | Unknown prices stay unknown | critical | offline_scripted | E-2, unknown ≠ 0 | e5a |
| AE-13 | Free text while paused | critical | offline_scripted | R3 | r3_hitl_input, e5a |
| AE-14 | Resume after restart | major | offline_postgres | DB-01 | db01 (skips without throwaway DB) |
| AE-15 | Invalid choice on resume | critical | offline_scripted | R3 | r3, e5a |
| AE-16 | Duplicate request | critical | partial | R3 SN2 (sequential); CONC-01 open | r3, e5a |
| AE-17 | Cross-user session access | critical | blocked | AUTH-01/02, SEC-01 | — |
| AE-18 | Partial failure after approvals | major | offline_scripted | R7a | r7a_logistics_routing, graph_flow |
| AE-19 | Finalization without valid PASS | critical | offline_scripted | P0-1 | p01_reapproval_and_finalize, r7a |

Exact node ids and every expected_* field are in the JSON file.
