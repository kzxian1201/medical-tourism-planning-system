# 01 — Baseline and change inventory (2026-12-04)

## Baseline as found

| Check | Result |
|---|---|
| Branch / HEAD / upstream | `overhaul/2026-11` at `1aea18b`, tracking `origin/overhaul/2026-11`, not ahead or behind |
| Staged changes | none |
| Previous sprint's work | present and uncommitted: 14 modified tracked files and the untracked sprint files (`tracing_config.py`, `model_registry.py`, `pricing_registry.py`, `fallback_policy.py`, `runtime_fallback.py`, the 2026-12-03/04 tests, the evaluation folders) |
| Previous evidence package | `2026-12-final-engineering-completion/MANIFEST.sha256`: **39/39 hashes match**. Nothing changed after that report. |
| RAM gate | free RAM 3.3 GB at start; 4.2–4.9 GB before every heavy run (gate is 3 GB) |

**Reused, not regenerated:**
- the ablation's first-stage numbers, which this sprint reproduced identically (doc 05 §2);
- the mock performance benchmark;
- the master evaluation summary;
- the previous RAG, keyword and judge analyses.

## Files changed in this sprint

### Runtime code

| File | Change |
|---|---|
| `ai_service/src/agentic/policies/data_governance.py` | Policy 1.0 → 2.0. Adds the Gleneagles ids and name rule, the fail-closed record eligibility, the register loader, `names_excluded_provider` and the runtime status vocabulary. |
| `ai_service/src/agentic/policies/runtime_record_register.json` (new) | Record-level disposition register. Metadata only. |
| `ai_service/src/agentic/tools/medical_knowledge_base_tool.py` | Passes provenance to the rule. A hospital query naming an excluded provider returns no records. |
| `ai_service/src/agentic/tools/medical_catalogue.py` | Passes provenance to the rule. |
| `ai_service/src/agentic/policies/intent_sovereignty.py` | Passes provenance to the rule. |
| `ai_service/src/agentic/tools/calculate_budget_tool.py` | The treatment seed-range reader now applies the governance rule. It was the one KB reader without it. |
| `ai_service/src/agentic/tracing_config.py` | `RedactingClient` also redacts run names and tags and drops `serialized`. |
| `ai_service/src/agentic/graph/fallback_policy.py` | A STRUCTURAL failure never falls back. |

### Tests

**New:**
- `test_record_level_governance_20261204.py` (83 tests)
- `test_tracing_http_boundary_20261204.py` (21 tests)
- `test_final_closure_verification_20261204.py` (12 tests)

**Changed:** each change was made by owner decision and is explained in a comment beside it.

| File | Change |
|---|---|
| `conftest.py` | New fixture `kb_rights_gate_neutral`. It is for retrieval-*mechanics* tests only. It neutralises only the fail-closed rights rule; the KPJ, Gleneagles and doctor rules stay active. |
| 11 mechanics modules | Use that fixture: `test_bm25_runtime_default`, `test_data02`, `test_data06`, `test_e4`, `test_e22_budget_lite`, `test_gap_kb1`, `test_h2`, `test_ic2`, `test_kb_schema_compat`, `test_medical_knowledge_base_tool`, `test_planner_retrieval_runtime_path`. `test_prohibited_provider_output_guard` uses it too. |
| `test_agent_arch_harness.py` | Neutralises the same rule inside its module fixture only. |
| `test_rag_ablation_20261204.py` | Neutralises the same rule inside its module fixture only. Adds the frozen keyword-query KW_R0 value 0.8125, which proves the test measures matching rather than the gate. |
| `kb_governance_delta.py` | Explicit Gleneagles delta on the frozen 30-case lookup baseline. It covers 10 rows, which only lose Gleneagles ids. |
| `test_gap_kb1_record_dates.py` | The expected returned-record count drops by those 10. |
| `test_data_governance_exclusion.py` | 4 real-KB tests updated to the decision. `test_real_kb_other_hospitals_unaffected` is now `test_real_kb_gleneagles_now_excluded`. |
| `test_e4`, `test_h2`, `test_planner_retrieval_runtime_path`, `test_prohibited_provider_output_guard` | Synthetic fixtures that used the real brand "Gleneagles" now use the fictional brand "Synthbrook". The ambiguity case (three entries of one brand) is kept. |
| `test_ic2_intent_sovereignty.py` | The Johor conflict case is now `..._melaka_...`. It uses Mahkota Medical Centre (Melaka) under the mechanics fixture. |
| `test_reliability_sprint_20261203.py` | `test_08b` now asserts *no* structural fallback, per Phase E item 13. |

**Traceability note:**
- `master_eval_2026_12/summarize.py` maps one category to the old test name `test_catalogue_clinic_in_johor_claimed_as_kl_is_a_conflict`.
- That script reads only its own historical JUnit file, dated 2026-12-03, so its recorded summary is unaffected.
- A future re-mapping must use the new name.

### Evaluation (new folder `ai_service/evaluation/final_data_governance_closure_2026_12/`)

- `build_runtime_record_register.py`
- `cross_encoder/run_ablation_with_ce.py`, which hash-pins the unchanged 2026-12-04 runner
- `cross_encoder/ce_latency.py`
- `cross_encoder/ce_analysis.py`
- `results/` and `cross_encoder/results/`

### Not changed

- README and the frontend: `git status frontend` is clean.
- The runtime KB file: sha256 `0784932f…` before and after.
- Seed JSON files.
- The OD-09 frozen RAG v1 scripts.
- Historical results.
- The previous evidence package.

### Outside the repository

The model files are in `E:/Utar/Degree/Y3/FYP/FYP 2/final-eval-evidence-20261201/models/ms-marco-MiniLM-L6-v2@233902d2/`, beside the existing isolated `dense-venv`. Nothing was installed into `.venv`.

**Backups:** pre-edit copies of `data_governance.py`, `tracing_config.py` and `fallback_policy.py` were kept in the session scratchpad.

## Previous manifest after this sprint

Re-verified at the end of the sprint: **37/39 match**.

The 2 differences are this sprint's intentional edits:

| File | Edit |
|---|---|
| `ai_service/src/agentic/tracing_config.py` | name, tag and serialized redaction (doc 08) |
| `ai_service/test/agentic/test_rag_ablation_20261204.py` | runtime-gate neutralisation in the fixture, plus the frozen keyword KW_R0 value |

The previous package's documents were not modified. Their manifest records the pre-sprint versions of those two files. The current versions are hashed in this package's `MANIFEST.sha256`.
