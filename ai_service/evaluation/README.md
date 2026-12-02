# ai_service/evaluation: index

**Evaluation-only code and data.** Nothing here is imported by the production runtime (`ai_service/main.py`, `ai_service/src/`). Every evaluation concept below is kept separate.

**Paths are fixed on purpose:**
- Runners and builders record their own sha256 in their results and in evidence freeze manifests.
- `agent_eval/run_agent_eval_v2*.py` are hash-protected.
- Renaming or editing these files would break result-to-code traceability.

So they are indexed here, not moved (repository consolidation 2026-11-26).

| Concept | Directory | Status | What it is |
|---|---|---|---|
| **RAG metrics evaluation** (KB retrieval metrics) | `rag_v1/`, `rag_v1_1/`, `rag_v1_2/` | historical | Successive versions of the KB retrieval metric runs, with their datasets and `results/` |
| **RAG method evaluation** (method comparison, record level) | `rag_method_v2/` | historical; engineering only | R0 / S1 / S2 / V1 / H1 / H2 on a **synthetic** corpus. Run it as `python -m ai_service.evaluation.rag_method_v2.run_rag_method_eval_v2`. |
| **RAG evaluation framework** (E1 passage-level method comparison, E2 quality) | `rag_eval_v3/` | current tooling | Outcome vocabulary, qrels and Dataset B validators, passage chunker (C2), E1 runner and E2 harness (C4). Frozen by `final-internal-execution-closure-20261126/evidence/spec_freeze.txt`. *"v3" is this framework's own version, not a successor of `rag_v1_*`.* |
| **RAG dataset** (candidate data) | `rag_dataset_v3/` (V3 data and builder); `rag_dataset_v4/` (V4 schema, validator, migration, neutralisation, V4.3 control-basis mapping C8) | candidate; not activated | Not Active KB data |
| **Data qualification** | `qualification/` | current tooling | Claim matching, unified gate, qualification builder |
| **Data integrity** | `data_integrity/` | current tooling | Integrity checks and readiness gate |
| **Data provenance** | `data_provenance_v1/` | historical slice | CC BY beds slice, with its own README |
| **Agent evaluation** (offline, behaviour) | `agent_eval/` | historical (v1, v1.1, v2, v2.0.1) | Scenario sets, runners and results. v2 and v2.0.1 runners are protected. |
| **Agent architecture evaluation** | `agent_arch/` | historical | Architecture comparison harness |
| **Agent Live** (bounded live evaluation) | `live_bounded_v1/` | prepared; **live pass NOT AUTHORIZED** | Harness, stub tools, test-key credentials, L01–L10 scenarios. Offline passes run through `ai_service/test/agentic/test_live_bounded_v1_harness.py`. |
| **KB lookup** | `run_kb_lookup_eval.py`, `kb_lookup_*.json` | historical | KB lookup baseline and results |
| **Registry** | `registry_v1.json` | current | Evaluation registry, checked by `test_evaluation_registry.py` |
| **Final evaluation package** (dataset, 4-method RAG, agent, whole system) | `final_eval_v1/` | current (2026-12-01) | Open-licence corpus (data.gov.my, World Bank, Wikipedia), 41 queries, RAG benchmark, scenario results; start at `final_eval_v1/README.md` |

**Not here:**
- **Whole-system evaluation:** BLOCKED. The offline checks are in `ai_service/test/agentic/test_whole_system_offline.py`.
- **Browser E2E (B3):** in `e2e/`, frozen.
