# RAG safety regression results

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | DETERMINISTIC_TEST (local) |


| Group | Command (pytest -q -p no:cacheprovider ...) | Result |
|---|---|---|
| Default selection / override / trace / failure | `test_bm25_runtime_default.py test_kb_retrieval_integration.py` | 46 passed / 0 failed / 0 skipped (5.2 s) |
| IC-1 + IC-2 (treatment, city, accessibility, evidence status) | `test_ic1_treatment_identity.py test_ic2_intent_sovereignty.py` | 65 passed / 0 failed / 0 skipped (5.5 s) |
| KB tool, H-2, lookup dataset, catalogue, planner path, transitions | `test_medical_knowledge_base_tool.py test_h2_kb_alias_and_order.py test_data02_deterministic_kb.py test_kb_schema_compat.py test_gap_kb1_record_dates.py test_e4_medical_catalogue.py test_planner_retrieval_runtime_path.py test_eval_cycle_20261202_transitions.py` | 129 passed / 0 failed / 0 skipped (12.2 s) |
| Unknown cost stays unknown; no booking claims; demo workflow | `test_e5a_workflow.py` | 27 passed / 0 failed / 0 skipped (12.3 s) |
| Auth / session ownership | `test_auth_api.py test_thread_isolation.py test_final_eval_v1_security.py` | 107 passed / 0 failed / 0 skipped (93.9 s) |
| Backend full (first run after the switch) | `pytest` (all) | 3156 passed / 2 failed / 16 skipped (378.8 s); failed: ai_service.test.agentic.test_agent_arch_harness::test_the_fixed_workflow_makes_no_routing_decision_and_abstains_on_unknowns, ai_service.test.agentic.test_rag_method_eval_v2::test_the_production_tool_reads_only_a_temporary_copy |
| Backend full (second run) | `pytest` (all) | 3157 passed / 1 failed / 16 skipped (377.7 s); failed: ai_service.test.agentic.test_rag_method_eval_v2::test_historical_rag_evidence_is_unchanged[ai_service/evaluation/rag_v1_2/run_rag_eval_v1_2.py-dddb123a06a6c489c16d318d0584d63831fbb0dce51168f55073763a3055567e] |
| Backend full (final) | `pytest` (all) | 3158 passed / 0 failed / 16 skipped (444.6 s) |

A second full run failed 1 test: the OD-09 frozen-evidence hash check for `rag_v1_2/run_rag_eval_v1_2.py`, which this
workstream had edited; the v1 / v1.1 / v1.2 scripts were restored byte-for-byte (see the switch report). The first full run's two failures were historical evaluation harnesses that build the production tool without a
strategy and had recorded keyword results (`agent_arch`, `rag_method_v2`); they were pinned to keyword (no scoring
change). Frontend: not affected (no frontend file or frontend-visible payload changed in this workstream; the demo
uses scripted agents and never calls the KB tool) - not re-run; last result 340/340 with tsc/lint/build clean
(final engineering closure, same day). RAM: minimum free 4.555 GB; gate 3.0 GB respected.

Constraint checks under the new default:
- wrong treatment: `hip replacement` -> no record, knee listed in `rejected_incompatible` (and RKB: 0 wrong-treatment records);
- wrong city: a Johor clinic for a Kuala Lumpur request never becomes a plan option (`clinic_city_mismatch`);
- missing city evidence: unresolved, visible note (IC-2 tests);
- unanswerable: `liver transplant` -> empty, PARTIAL, "Do not invent"; providers not in the KB -> PARTIAL (below);
- provider-claimed vs verified accessibility, unknown cost not zero: unchanged (IC-2, e5a).
