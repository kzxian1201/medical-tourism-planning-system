# Agent harness engineering assessment

Two different things share the word "harness":
- **Evaluation harness**: runs fixed cases, records trajectories, scores them (`ai_service/evaluation/agent_arch/harness.py`).
- **Runtime harness**: everything that controls a live agent run (model interface, tools, context, limits,
  state, approvals, recovery, observability). In GoWell this is the production LangGraph graph plus the
  `create_agent` planners and their middleware, not the evaluation harness.

## D1. Evaluation harness maturity
| Capability | Status | Evidence |
|---|---|---|
| Fixed versioned dataset, hashes recorded | Existing | `rag_eval_dataset_v1.json` sha256 in every result |
| Shared tools/conditions across architectures | Existing | `harness.py` `Tools`, MAX_STEPS = 6 |
| Trajectory capture (LangSmith-compatible fields) | Existing | `Trace.add` |
| Deterministic scoring, reproducibility test | Existing | `test_agent_arch_harness.py` (8) |
| Negative controls (violations detectable) | Existing | tests for B/C |
| Real model in the loop | Missing (not authorised) | policy stand-ins only |
| End-to-end task cases against the production graph | Missing | AE-* dataset is a design (`AGENT_OVERALL_EVALUATION_FRAMEWORK.md`) |
| Token / cost metrics | Missing (no model) | — |
Maturity: a sound, reproducible **architecture-pattern** harness; not yet an agent-quality benchmark.
Caveat: D's safety results hold by construction (claims rebuilt from evidence).

## D2. Runtime harness capabilities in GoWell
| Capability | Status | Evidence |
|---|---|---|
| Model interface and provider selection | Existing | `utils/models_factory.py` (Gemini; Groq auditor; ordered fallback candidates `planner_fallbacks`) |
| Model fallback at runtime | Not verified | candidates function exists (`models_factory.py:83-107`); runtime iteration not traced here |
| Prompt management | Partially implemented | prompt files `src/agentic/prompt/*.txt`, `PROMPT_VERSION` (`config.py:343`), prompt-integrity test (`test_c7_prompt_integrity.py`); no prompt registry or A/B |
| Tool registry and permissions | Existing | per-agent allow-lists; `test_agent_tool_permissions.py`; no write tools |
| Context assembly | Existing | fresh single-message prompt per department (`medical_subgraph.py:196-220`) |
| Context/token control | Partially implemented | `SummarizationMiddleware`, `ModelCallLimitMiddleware`, `ToolCallLimitMiddleware` in all three agents; no token budget per run |
| Retry and timeout | Existing (under review) | OD-4 graph-owned ledger (`graph/retry_budget.py`); per-call timeouts |
| Termination conditions | Existing | call limits, 3 attempts, interrupts, `close_early` |
| Human approval | Existing, non-standard | static `interrupt_before` + R3 validation (`main.py:315-531`); official docs recommend dynamic `interrupt()` for HITL |
| Checkpoint and resume | Existing | MemorySaver / AsyncPostgresSaver; restart validated on a disposable PostgreSQL only |
| Observability | Partially implemented | `callbacks.py` RunReportHandler: per-node ms, model/tool calls, tokens; 17 reports exist, all scripted (0 model calls); logs not redacted (OBS-01) |
| Error handling | Existing, with a gap | fail-closed verifier; generic stream error; raw exception text reaches proposals (AG-05) |
| Idempotency / concurrency control | Missing | no per-session lock (CONC-01) |
| Identity and ownership | Missing | AUTH-01/02 |
| Long-term memory | Not required for current demo | — |

## HITL sequence check (official semantics vs GoWell)
Frontend select → `POST /chat/stream` → `_select` validates the id against the paused step → `aupdate_state` →
`astream_events(None)` resumes → next pause or finalize → output guard.
| Risk | GoWell today | Evidence / status |
|---|---|---|
| Node re-execution on resume | With static `interrupt_before` the next node starts fresh; a crash mid-node re-runs that node (documented OD-4 limit) | acceptable |
| Stale checkpoint / stale card | Choice re-validated against the current paused step | handled (R3) |
| Repeated approval | Second select after the step advanced is validated against the new step | handled in practice; not tested concurrently |
| Duplicate execution | Two concurrent requests can both read and resume | **open** (CONC-01) |
| Unauthorised resume | Any holder of the session id | **open** (AUTH-01/02) |
| Resume of an unknown or lost session | redo rejected (S1); select → "nothing is waiting" | handled |

## D4. Interview relevance (claim → evidence that supports it)
| Topic | Supportable now | Evidence | Gap |
|---|---|---|---|
| What a harness is; model vs workflow vs eval runner | Yes | this document; D2 table | — |
| Controlling tool calls | Yes | allow-lists, call-limit middleware, harness D guard | no live traces |
| Preventing loops | Yes | call limits, OD-4 3 attempts, harness C cap test | — |
| Context and token budgets | Partly | summarisation, per-department prompts, token counting in run reports | no measured token data |
| Evaluating trajectories | Partly | harness traces + metrics | no model trajectories |
| Interrupts and recovery | Yes | R3, DB-01 restart tests, static vs dynamic interrupt trade-off | concurrency untested |
| Improving from trace evidence | No | instrumentation only | needs live runs |

## D5. Minimal staged improvements (no new framework)
1. Doc fix: add the four harness caveats to the comparison report (S, no approval beyond docs).
2. Scripted AE-runner: score AE-* cases against the real graph with the existing scripted agents (S-M; offline).
3. Per-session lock + duplicate-request test (M; closes CONC-01; needs approval: production code).
4. Live smoke (E-1) to fill C6 and trajectory evidence (M; needs credentials and cost approval).
5. R8 `interrupt()` migration design (M-L; after the demo; approval).
