# Evaluation Registry v1

> **Status note (2026-11-28, Portfolio v1.0).** This registry and its cases are kept as recorded on 2026-11-17 and 2026-11-18. The current results are indexed in [`../assessment/TEST_RESULT_INDEX.md`](../assessment/TEST_RESULT_INDEX.md), with agent evaluation in `../assessment/04_AGENT_EVALUATION.md` and retrieval in `05A` and `05B`.
> - **SEC-04:** backend authentication and session ownership have since been implemented and tested offline (`../assessment/06_SECURITY_PRIVACY_PERSISTENCE.md` §1). The machine-readable registry still records SEC-04 as of its own date.
> - **Live model:** no live-model evaluation has been run.

Created 2026-11-17, updated 2026-11-18. Machine-readable source: `ai_service/evaluation/registry_v1.json`
(26 cases since 2026-11-18; it held 24 before, although earlier documents said 25 in error),
checked by `ai_service/test/agentic/test_evaluation_registry.py` (every cited file and test function
must exist). Cases cite existing tests; no test suite was duplicated.

## Execution modes (never pooled into one score)
- **deterministic**: plain code, no model (rules, budget, lookup, Firestore rules on the local emulator).
- **mocked**: fake agents or transports inside the real graph and API.
- **scripted**: the E-5 demo-mode scripted agents (synthetic scenario), through the real app.
- **live_model**: a real LLM provider. **None has been run** (E-1 deferred).

## Cases

| ID | Category | Mode | Scenario | Status |
|---|---|---|---|---|
| DET-01 | Business correctness | deterministic | Strict A recovery check | PASS |
| DET-02 | Business correctness | deterministic | Unknown costs never zero; tri-state within-budget | PASS |
| DET-03 | Business correctness | deterministic | Currencies kept apart, never converted | PASS |
| DET-04 | Business correctness | mocked | Invalid budget stops the medical step (W2-3) | PASS |
| DET-05 | Business correctness | mocked | Currency mismatch blocks (W2-3) | PASS |
| WF-01 | Workflow | mocked | Free text never resumes or approves (R3) | PASS |
| WF-02 | Workflow | mocked | Unknown or foreign option ids rejected | PASS |
| WF-03 | Workflow | mocked | Finalize only with a PASS for the exact pair | PASS |
| WF-04 | Workflow | scripted | Demo journey through the real API (E-5A) | PASS |
| WF-05 | Workflow | scripted | Browser journey to the logistics pause (B3) | PASS (owner-reported) |
| KB-01 | KB lookup | deterministic | `medical_knowledge_base` tool on the lookup dataset | PASS (measured, see below) |
| KB-02 | KB lookup | deterministic | E-4 catalogue matcher on the lookup dataset | PASS (measured, see below) |
| KB-03 | KB lookup | deterministic | Record dates returned by the tool | PASS since 2026-11-18 (GAP-KB-1 accepted and closed; was KNOWN GAP) |
| KB-04 | KB lookup | deterministic | Deterministic seed-faithful rebuild (DATA-02) | PASS on the staged database (not activated) |
| GP-01 | Groundedness | deterministic | Medical source labels; nothing "verified" | PASS |
| GP-02 | Groundedness | scripted | Synthetic data disclosed; unknown never synthetic | PASS |
| GP-03 | Groundedness | scripted | No booking or availability claims | PASS |
| GP-04 | Groundedness | scripted | KB verification status reaches the final plan, never upgraded (DATA-06) | PASS |
| REL-01 | Reliability | mocked | Verifier failure fails closed | PASS |
| REL-02 | Reliability | mocked | Retry budget (OD-4) | PASS (OD-4 under owner review) |
| REL-03 | Reliability | mocked | Failed logistics never offered for approval (R7a) | PASS (R7a/OD-3 under owner review) |
| SEC-01 | Security | deterministic | Firestore ownership rules (emulator) | PASS (11/11 at B2 acceptance; not rerun) |
| SEC-02 | Security | deterministic | Tests never reach the developer database | PASS |
| SEC-03 | Security | deterministic | Agent tool permissions; demo mode refused in production | PASS |
| SEC-04 | Security | — | Backend authentication and session ownership | **KNOWN GAP** (not implemented) |
| PERF-01 | Performance and cost | live_model | Latency, calls, tokens, cost | **BLOCKED** (no live runs) |

"PASS" means the cited tests passed in the offline run of 2026-11-17; it is not owner acceptance.

## Knowledge-base lookup baseline (2026-11-17)

This evaluates the **keyword lookup** the system really has. It is not a RAG evaluation: there are no
embeddings, no vector search and no reranking.

- Dataset: `ai_service/evaluation/kb_lookup_cases.json`, 30 cases over the 2024 seed knowledge base
  (8 hospitals, 5 treatments, 7 doctors, 5 visa records): 11 exact, 4 partial, 2 abbreviations,
  4 variants (synonym, spelling, dropped or changed word), 3 ambiguous, 6 not in the knowledge base.
  Doctor and visa cases apply to the tool only (the catalogue covers hospitals and treatments).
- Runner: `python ai_service/evaluation/run_kb_lookup_eval.py --out <file>`; copies the database to a
  temporary folder (the real file's sha256 `0784932f…` was unchanged before and after).
- Results: baseline `ai_service/evaluation/kb_lookup_baseline_2026-11-17.json` (kept unchanged);
  after the GAP-KB-1 fix `ai_service/evaluation/kb_lookup_results_2026-11-18.json`. Same dataset
  (sha256 `26179563…`), same database (`0784932f…`), same runner.

| Metric (definition) | Tool, 2026-11-17 | Tool, 2026-11-18 | Catalogue matcher (both runs) |
|---|---|---|---|
| Top-1 (answerable cases whose first result is expected) | 20/21 | 20/21 | 16/19 |
| Recall@3 (mean share of expected entities in the first 3) | 0.952 | 0.952 | 0.842 |
| MRR (mean 1/rank of the first expected entity) | 0.952 | 0.952 | 0.842 |
| Abstention (not-in-KB cases returning nothing) | 6/6 | 6/6 | 6/6 |
| Ambiguity-safe (tool: only acceptable entities; matcher: no match) | 3/3 | 3/3 | 3/3 |
| Provenance: source named | 29/29 results | 29/29 | 16/16 |
| Provenance: record date equals the stored date | **0/29** | **29/29** | 16/16 |

The fix changed only the dates: all 58 returned id lists are identical between the two runs. The date
metric measures fidelity to the stored date, not whether the date is true (GAP-KB-3).

Misses: the tool misses "Total Knee Arthroplasty" (synonym); the catalogue matcher also misses
"Sunway Medical Center" (US spelling) and "Prince Court Hospital" (changed word), by design of its
strict rule. Limits: a 13-entity knowledge base and a developer-written dataset, so the numbers show
behaviour on known cases, not real-world retrieval quality.

## Deterministic rebuild comparison (2026-11-18, DATA-02)

Same dataset and runner (`--db` evaluates a copy of another database). All 58 returned id lists are
identical; top-1, Recall@3, MRR, abstention, ambiguity-safe and source-named are unchanged for both
systems. The original date metric counts known dates only and falls from 29/29 to 1/29 (tool) and
16/16 to 0/16 (catalogue), because rebuilt records have no date unless the seed states one; the new
`provenance_date_faithful` metric (unknown reported as unknown counts) is 29/29 and 16/16. Details:
`docs/progress/data-02-deterministic-kb-rebuild.md` §4.

## Golden dataset (`ai_service/test/golden_dataset.json`): mapping for live evaluation after E-1

12 cases (`TC_001`–`TC_012`), used only by `ai_service/test/test_pipeline.py`, which is a live-model
evaluation script and is not collected by the offline suite. It is **not** an offline test set: its
expectations are about live model behaviour (tool calls, wording). Required mapping before use:

| Legacy expectation | Current contract |
|---|---|
| `must_trigger_status: "Budget_Insufficient"` (TC_001) | `ProposalStatus.NEEDS_REVIEW` with the medical over-budget stop (beyond `BUDGET_TOLERANCE`), or `NEEDS_INPUT` for an invalid budget (W2-3) |
| `"Plan_Finalized"` (TC_003, TC_005, TC_007) | `ProposalStatus.PLAN_FINALIZED`, reached only after three approvals and an accepted verifier PASS; the evaluation must drive the pauses with structured choices |
| `"Plan_Failed"` (TC_011) | `ProposalStatus.FAILED` (or `DRAFT` when the graph stops for input) |
| `forbidden_routes: ["travel_dept", "logistics_dept"]` | Unchanged node names |
| `must_call_tools` | Current names exist: `medical_knowledge_base`, `get_weather_data`, `web_research_tool`, `update_visa_knowledge_tool`, `calculate_budget_tool`, `currency_converter`, `update_user_preferences`; `calculate_budget_tool` is called by the finalize node, not by an agent |
| TC_009 "currency conversion" | Conflicts with the current design: no conversion is used in budgets; a currency mismatch stops the plan (W2-3). Rewrite the case |
| TC_002 / TC_007 fly-safe | Now decided deterministically by the Strict A recovery check with an explicit treatment date; the profile must include `treatmentDate` and `returnDate` |
| `semantic_requirements` | Need an LLM or human judge; record judge prompts and agreement before trusting scores |

None of this was run: live evaluation needs owner authorisation (E-1).
