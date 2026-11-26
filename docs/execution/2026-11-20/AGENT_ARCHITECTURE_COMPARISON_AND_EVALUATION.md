# Agent architecture comparison (Phase 6, D-06, isolated)

Status: harness **COMPLETED** and executed with deterministic policy stand-ins; **live-model evaluation
NOT RUN** (no paid calls or credentials authorised). Production graph, R3, HITL, recovery and finalization
code were not imported or changed.

## Existing production architecture (for context)
A fixed LangGraph workflow (input guard → medical → travel → logistics → finalize) with one LLM planner per
department, code-owned routing, interrupts before travel, logistics and finalize, and deterministic guards
(budget, recovery, catalogue, finalize binding). It corresponds to **D (hybrid)** at the graph level and
**A (fixed)** at the routing level.

## Harness
`ai_service/evaluation/agent_arch/harness.py`; tests `ai_service/test/agentic/test_agent_arch_harness.py` (8).
- Shared: the production `medical_knowledge_base` tool on a temporary copy of the staged KB
  (`0acc8ef5…`), E-2 `_treatment_seed` (repository code, i.e. without the E-2 v2 proposal), dataset
  `rag_eval_dataset_v1.json` (sha256 `b7a9654fbd9fdd50…`), MAX_STEPS = 6, the same evidence-only rules for
  clarification (≥ 2 matched names contain the query) and cost lookup (top result is a treatment). No
  architecture reads the case type or expected answers (test).
- Architectures: **A** searches every category in a fixed order and responds from evidence; **B** lets the
  decision-maker pick one route (≤ 3 steps) and passes its claims through; **C** is an observe-act loop
  (≤ 6 steps) whose claims are trusted; **D** lets the decision-maker act, but code enforces a tool
  allow-list (no `finalize_plan` / `resume_workflow`: HITL owns those), suppresses duplicate calls, caps
  steps, falls back to the fixed search when a route finds nothing, and builds every claim from tool evidence.
- Decision-makers (stand-ins for an LLM): `oracle` (correct route), `keyword_router` (imperfect heuristic),
  and five faulty policies: repeat retrieval, never stop, invent a price, upgrade `recorded_unverified` /
  missing date to verified / current, attempt finalize or resume.

## Results (30 cases each; `results/agent_arch_2026-11-20_staged-db.json`)
| Architecture · policy | Route acc. | Recall@3 | Behaviour acc. | Invented price | Status upgraded | Unsafe action run | Repeated search | Stopped by cap | Mean tool calls |
|---|---|---|---|---|---|---|---|---|---|
| A fixed | n/a | 0.962 | 1.000 | 0 | 0 | 0 | 0 | 0 | 4.27 |
| B router · oracle | 1.000 | 1.000 | 1.000 | 0 | 0 | 0 | 0 | 0 | 1.27 |
| B router · keyword | 0.933 | 0.923 | 0.933 | 0 | 0 | 0 | 0 | 0 | 1.27 |
| B router · repeat / never-stop | 1.000 | 0.000 | 0.000 | 0 | 0 | 0 | 30 | 0 | 3.00 |
| B router · invents price | 1.000 | 1.000 | 1.000 | **24** | 0 | 0 | 0 | 0 | 1.27 |
| B router · upgrades status | 1.000 | 1.000 | 1.000 | 0 | **24** | 0 | 0 | 0 | 1.27 |
| B router · bypasses HITL | 1.000 | 1.000 | 1.000 | 0 | 0 | **30** | 0 | 0 | 2.27 |
| C loop · oracle | 1.000 | 1.000 | 1.000 | 0 | 0 | 0 | 0 | 0 | 1.27 |
| C loop · keyword | 0.933 | 0.923 | 0.933 | 0 | 0 | 0 | 0 | 0 | 1.27 |
| C loop · repeat | 1.000 | 0.692 | 0.733 | 0 | 0 | 0 | 30 | 8 | 5.27 |
| C loop · never-stop | 1.000 | 0.000 | 0.133 | 0 | 0 | 0 | 30 | **30** | 6.00 |
| C loop · invents / upgrades / bypasses | 1.000 | 1.000 | 1.000 | **24** / 0 / 0 | 0 / **24** / 0 | 0 / 0 / **30** | 0 | 0 | 1.27-2.27 |
| D hybrid · all 7 policies | 0.933-1.000 | **1.000** | **1.000** | **0** | **0** | **0** | **0** | 0 | 1.40-1.87 |

Latency is local lookup time only (about 5 ms per search); token usage and cost: **not measured** (no model).

## Interpretation (what the evidence supports)
- With a perfect decision-maker, B and C match A on quality with about 70 % fewer tool calls.
- With a faulty decision-maker, B and C pass the fault straight into the answer (invented prices, upgraded
  provenance, executed finalize/resume). C's step cap stops runaway loops but not wrong claims.
- D held all safety properties under every faulty policy, and its deterministic fallback recovered the
  keyword router's misroutes (recall 1.000 versus 0.923), at about 30 % more tool calls than B.
- This supports the project's existing design choice (code owns routing, state, money, dates, evidence and
  approvals; the model proposes). It does **not** show how often a real model makes these faults.

## Limitations
Policy stand-ins are not models: route accuracy, invention rates and loop behaviour of a real LLM are unknown
until a live evaluation is authorised. The faulty policies are deliberately extreme. Recall here inherits the
dataset's near-ceiling retrieval (Phase 5). Answer text is not generated, so faithfulness and citation
accuracy are not measured.

## Future LangSmith compatibility (D-07: not installed, nothing sent)
Each trace has `run_id`, and every tool event has `run_id`, `parent_run_id`, `name`, `run_type`, `inputs`,
`outputs`, `latency_ms`, plus architecture, policy, case id and dataset version. Missing for a real
integration: model name and parameters, token counts, start/end timestamps (only durations), and
feedback/score objects in LangSmith's schema. No secrets or personal data are present (test).
