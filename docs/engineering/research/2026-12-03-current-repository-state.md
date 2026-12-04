# GoWell MY: current repository state (read-only baseline)

> This describes HEAD `1aea18b` before the reliability sprint. The model IDs, fallback gate and run-report fields have since changed in the uncommitted working tree; see the decision report §19.

- **Date:** 2026-12-03
- **Method:** read-only inspection of Git, source code and the installed virtual environment. No tests were run, no code was changed, and no model APIs were called. `.env` was not read because it holds secrets.
- **Confidence labels:** IMPLEMENTED_AND_VERIFIED, IMPLEMENTED_BUT_NOT_LIVE_VERIFIED, PARTIALLY_IMPLEMENTED, DOCUMENTED_ONLY, PROPOSED_ONLY, NOT_IMPLEMENTED, UNKNOWN.

> Fact categories used below: **[V]** verified in this session · **[H]** historical, taken from earlier reports and not re-verified · **[U]** unverified or inaccessible.

## 1. Git baseline

| Item | Value | Category |
|---|---|---|
| Current branch | `overhaul/2026-11` | [V] |
| HEAD | `1aea18bbf6fd30d343b414d29c1c9018813dbfb3`: "test: make IC2 catalogue checks CI-reproducible" | [V] |
| `main` (local) | `1aea18b` | [V] |
| Remote `main` / `overhaul/2026-11` | both `1aea18b`, checked with `git ls-remote origin` | [V] |
| Ahead/behind | 0/0 on both branches | [V] |
| Tracked changes | none; the tracked working tree is clean | [V] |
| Untracked items | `.claude/`, `1`, `c`, `Claude outputs/`, `GoWell MY UIUX.pdf`, `current uiux.odp`, `ai_service/evaluation/final_governance_closure_2026_12/regression_ci40_fix/`, the demo `.webm`, `docs/reference/SE_2104727_FYP Report…pdf`, `docs/reference/original-fyp`. All were left untouched. | [V] |
| GitHub Actions | CI #41 and #42 green on `1aea18b` | [H]. `gh` CLI is not installed, so CI was not re-checked [U] |
| Last full test result | BE 3158/0/16, FE 340 | [H], not re-run (per the task rules) |
| Free RAM at start | 3.31 GB (just above the 3 GB gate) | [V] |

This session adds only new untracked files: `docs/engineering/**` and `.claude/skills/official-docs-research/`.

## 2. LLM integration

| Aspect | Evidence | Status |
|---|---|---|
| Central model construction | `ai_service/src/agentic/utils/models_factory.py`. `get_model(role)` at L188 is the only construction path. Roles are `planner`, `curator`, `verifier` and `auditor` (L13). Callers: 5 agents and 2 evaluators. No duplicate construction was found. | IMPLEMENTED_AND_VERIFIED (code) |
| Providers | Google Gemini through `langchain_google_genai.ChatGoogleGenerativeAI` (L29–62), Developer API only. Groq through `langchain_groq.ChatGroq` (L64–91), used for the auditor only. | IMPLEMENTED |
| Model IDs (code defaults) | `config.py` `ModelConfig` L218–227. Planner `gemini-3.7-flash`, with fallbacks `gemini-3.6-flash`, `gemini-3.5-flash` and `gemini-3.5-flash-lite`. Curator and verifier `gemini-3.5-flash-lite`, with fallbacks `gemini-3.1-flash-lite` and `gemini-2.5-flash-lite`. Auditor `openai/gpt-oss-120b`, with fallback `qwen/qwen3.6-27b`. The primaries can be overridden with `PLANNER_MODEL`, `CURATOR_MODEL`, `VERIFIER_MODEL` and `AUDITOR_MODEL`; the fallback lists cannot. | [V] code. Values in `.env`: [U] |
| **Model ID currency** | The official Gemini changelog (2026-10-08) deprecates `gemini-3.7-flash` (auto-routed to `gemini-3.8-flash`) and `gemini-3.5-flash` (auto-routed to `gemini-3.6-flash`). Groq lists `qwen/qwen3.6-27b` as deprecated, with a shutdown date of 2026-09-14 that has passed. See the initial review. | **Defect (attribution and reproducibility)** |
| Runtime fallback | The `get_model` docstring (L192–195) says runtime fallback "is done with LangChain's fallback middleware". No `ModelFallbackMiddleware` or `with_fallbacks` exists anywhere in `src/`. `graph/retry_budget.py` L10 confirms: "create_agent has no retry or fallback middleware". Fallback candidates are used only when a model **fails to construct**, for example when a key is missing. Every Gemini candidate shares one key, so that fallback protects nothing at call time. | **NOT_IMPLEMENTED** (and the docstring is inaccurate) |
| Pinned-model mode | `GOWELL_PIN_MODELS` (L179–203) uses only the primary, for live evaluation. | IMPLEMENTED_AND_VERIFIED (tests [H]) |
| Structured output | Department agents use `create_agent(..., response_format=ProviderStrategy(schema=...))`: `medical_planning_agent.py` L75, `travel_arrangement_agent.py` L79, `travel_logistics_agent.py` L70, `verification_agent.py` L102. Two places use `with_structured_output`: `knowledge_registrar_agent.py` L44 and `knowledge_validator_agent.py` L36. **ProviderStrategy depends on the provider's native schema support**, which makes it a capability assumption specific to each provider. | IMPLEMENTED |
| Tool calling | `create_agent` with tools. Limits come from `ModelCallLimitMiddleware` and `ToolCallLimitMiddleware` (planner 10 per run, 50 per thread; verifier 3/10). Tools are read-only lookups (KB, flights, IATA). No booking or payment side effects were found. | IMPLEMENTED |
| Retry / timeout | SDK level: a single attempt (`GEMINI_SDK_ATTEMPTS=1`, `GROQ_SDK_RETRIES=0`, L20–21). Graph-owned budget: `MAX_ATTEMPTS=3` with backoff of 1 s and 2 s and a 180 s attempt timeout (`retry_budget.py` L35–40). The budget is checkpointed in state. | IMPLEMENTED_AND_VERIFIED (tests [H]) |
| Error classification | `graph/retry_classification.py` `FailureReason` (L28–45) has 17 classes: timeouts, connect/disconnect, 408/5xx, rate-limit vs ambiguous 429 vs daily quota, TLS, invalid request or output, tool limit, cancelled, unknown. | IMPLEMENTED_AND_VERIFIED (tests [H]) |
| Token / cost | `callbacks.py` `RunReportHandler.on_llm_end` reads `usage_metadata` (L259–270). `cost_guard.py` `CostGuard` enforces a pre-call cost ceiling from `GOWELL_PRICING_JSON`; a zero price is refused (C6). | IMPLEMENTED_BUT_NOT_LIVE_VERIFIED (live use was gated earlier [H]) |
| Streaming | `main.py` L192–212 maps `astream_events(v2)`. `on_chat_model_stream` tokens are forwarded as `TokenEvent` **only for nodes outside the department set**; department structured-output tokens are suppressed. | IMPLEMENTED |
| Installed but not used | The `.venv` also contains `langchain-openai 1.1.7`, `openai 2.54.0`, `langchain-community 0.4.1` and `langchain-classic 1.0.8`. `src/` imports none of them, and `requirements.txt` does not list them. | NOT an integration |

## 3. LangGraph / LangChain

| Aspect | Evidence | Status |
|---|---|---|
| Graph | `graph/graph.py` `create_main_graph` (L465), with medical, travel and logistics subgraphs in `graph/subgraphs/` | IMPLEMENTED |
| Interrupts | `interrupt_before=["travel_dept","logistics_dept","finalize"]` when a checkpointer exists (L516–527) | IMPLEMENTED_AND_VERIFIED (tests [H]) |
| Checkpointer | `graph/server.py` L57–76 uses `AsyncPostgresSaver` when it is configured; otherwise it falls back to `MemorySaver`. `checkpointing.py` restricts deserialisation to domain types (`allowed_msgpack_modules`). Production refuses to start without Postgres. | Dev: IMPLEMENTED. Postgres: IMPLEMENTED_BUT_NOT_LIVE_VERIFIED (Postgres start refused, P1-N1 [H]) |
| Sessions | `session_registry.py` is in-memory and per process. Sessions are lost on restart and not shared across workers (AUTH-OD-06). | PARTIALLY_IMPLEMENTED (single worker only) |
| Plan auditor | `evaluators/plan_evaluator.py` runs Groq offline and pushes LangSmith feedback (`Client()` L50). It is **not** in the runtime graph (`graph.py` L336 comment). | IMPLEMENTED_BUT_NOT_LIVE_VERIFIED |

## 4. Evaluation (existing evidence; not re-run)

All of the following is [H] from prior closure reports. The directories exist under `ai_service/evaluation/` [V].

- RAG: `rag_v1*`, `rag_method_v2`, `rag_eval_v3`, `rag_dataset_v3/v4`, and the BM25 runtime switch. BM25 is the runtime default (`GOWELL_KB_RETRIEVAL`).
- Ground Truth: GT v1.1. Agent scenarios: `final_eval_v1` (30 scenarios), `agent_eval`, `live_bounded_v1` (cap and pin guards), and `live_llm_preparation_2026_12` (prepared, not executed).
- Evaluator independence: the auditor role uses a different provider (Groq). This is offline only and was not live-verified.
- Datasets are author-written or open-licence. The KPJ and doctor records are withheld (governance remediation [H]).

## 5. Observability

| Capability | Evidence | Status |
|---|---|---|
| Run report per graph invocation (JSON, metadata only) | `callbacks.py` `RunReportHandler` (L201–343) writes to `log/runs/`. On by default in dev and off in production (L34–39). | IMPLEMENTED_AND_VERIFIED (tests [H]) |
| Node-level timing | `_Span` plus `on_chain_start/end`, using `_node_path` (L52–70) | IMPLEMENTED |
| Model-call timing, tokens, model id | `_ModelCall` and `on_llm_end` (L73–83, L259–270) | IMPLEMENTED |
| Tool-call records (no arguments) | `on_tool_start/end/error` (L279–292) | IMPLEMENTED |
| Gate decision trace | `decision_trace.py` records codes, enums and counts only | IMPLEMENTED |
| Retry records | `RetryRecord` in the state `retry_ledger` (checkpointed) | IMPLEMENTED |
| **Fallback records** | No runtime fallback exists, so nothing is recorded | NOT_IMPLEMENTED |
| Model-call cap | `ModelCallBudget` (L126–198) | IMPLEMENTED |
| Redaction | Prompts, outputs and tool arguments are excluded by design (L7–9) | IMPLEMENTED (by omission) |
| Distributed trace ID / OTel / trace propagation | Not found. The per-invocation `run_id` and `thread_id` exist, but there is no trace context across HTTP, graph and model calls. | NOT_IMPLEMENTED |
| LangSmith tracing | Forced off unless `GOCARE_TRACING` is set: `env.py` L51–54 and `main.py` L78–86 call `langsmith.configure(enabled=False)` | DISABLED BY DESIGN |
| Langfuse / OTel SDKs | Not installed | NOT_IMPLEMENTED |
| Alerting / monitoring | None | NOT_IMPLEMENTED |

## 6. Limitations re-checked

| Limitation | Current code evidence | Changed since earlier reports? |
|---|---|---|
| In-memory sessions and checkpoints in dev | `session_registry.py` header, `server.py` L73–76 | No |
| Durable persistence | Postgres path exists; production requires it; not live-verified | No |
| Multi-worker | The session registry is per process | No |
| Restart recovery | Lost with MemorySaver | No |
| Real live planning completion | No new live evidence found | No [H] |
| Runtime KB evidence | BM25 default [H] | No |
| Tracing privacy | Off by default; run reports hold metadata only | No |
| **Model IDs vs provider catalogue** | 2 of 4 planner IDs and 1 of 2 auditor IDs are deprecated upstream | **New finding** |
| **"Runtime fallback via middleware"** | The docstring claims it, but the code does not do it | **New finding** |

## 7. Summary

- The architecture is already **provider-seamed at one point**: `get_model(role)` returns a LangChain `BaseChatModel`. It is **Gemini-specific in practice**: three of four roles, ProviderStrategy schema reliance, and Gemini-specific credential guards.
- Observability is a **sound local, privacy-first span recorder**, but it is not distributed tracing.
- The two new defects are about **evidence quality**: deprecated and auto-routed model IDs, and the inaccurate fallback docstring. Neither is a runtime crash today.
