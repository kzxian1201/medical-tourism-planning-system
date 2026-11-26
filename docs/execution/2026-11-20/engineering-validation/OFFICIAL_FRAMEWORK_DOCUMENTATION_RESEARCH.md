# Official framework documentation research

Research date: 2026-11-20. Source: official LangChain documentation (`docs.langchain.com`, fetched as the
pages' `.md` variants via its `llms.txt` index). Installed: langchain 1.3.14, langchain-core 1.5.3, langgraph
1.2.10, langgraph-checkpoint-postgres 3.0.4, langsmith 0.6.6 (installed, no usage found), deepagents not installed.
Latest on PyPI (19 Nov check): langchain 1.5.2, langgraph 1.2.23, langsmith 0.15.0, deepagents 0.7.40.

## Findings (Capability → Official source → GoWell relevance → Recommendation)

| Capability | Official source | GoWell MY relevance | Recommendation |
|---|---|---|---|
| Dynamic `interrupt()` + `Command(resume=…)`; the node **restarts from the beginning** on resume, so code before `interrupt` re-runs | https://docs.langchain.com/oss/python/langgraph/interrupts | GoWell uses **static** `interrupt_before` (`graph.py:437-449`) and `aupdate_state` for choices | Keep for the demo; record the divergence |
| "Static interrupts are **not** recommended for human-in-the-loop workflows. Use the `interrupt` function instead." | same page, "Debugging with interrupts" | Direct conflict with the current HITL mechanism; mitigated by R3 validation of choices; migration = deferred R8 | **P2 after the demo**: design R8 (`interrupt()` migration) with R3 tests as the contract; needs approval |
| `thread_id` is "your persistent cursor"; reusing it resumes the same checkpoint | interrupts; https://docs.langchain.com/oss/python/langgraph/persistence | Confirms AUTH-02: a client-chosen `thread_id` gives access to that checkpoint | Owner-keyed thread ids (SEC-01 A-2) |
| `AsyncPostgresSaver`; `thread_id` column limited, keep < 255 chars | persistence | Owner-keyed `uid:session_id` ≈ 28 + 36 chars: fits | Note for SEC-01 |
| Streaming examples use `stream_events(..., version="v3")` | interrupts | GoWell: `astream_events(..., version="v2")` (`main.py:727`) on 1.2.10 | Version-dependent; check before any LangGraph upgrade (the 1.2.10 advisory, GHSA-3fx2, makes an upgrade likely) |
| `create_react_agent` deprecated in favour of LangChain `create_agent` | https://docs.langchain.com/oss/python/releases/langgraph-v1 | GoWell already uses `create_agent` | None |
| `config_schema` → `context_schema` (deprecation warning observed in GoWell tests, `graph.py:395`) | installed-version behaviour (warning text) | Cosmetic until removal in 2.0 | P3 when upgrading |
| Built-in middleware: Tool call limit, Model call limit, Summarization, Model retry, Model fallback, Tool retry, Tool error, Human-in-the-loop, PII detection, LLM tool selector, Model router, Context editing, To-do list, Rubric grading, … | https://docs.langchain.com/oss/python/langchain/middleware/built-in | GoWell uses Tool/Model call limits and Summarization in all three agents; retries are graph-owned (OD-4) by design, SDK retries disabled | Keep OD-4 ownership; **PII detection** middleware is worth evaluating against GAP-OBS (logs) — research only |
| `HumanInTheLoopMiddleware` with `interrupt_on`: approve / edit / reject / respond per tool call | https://docs.langchain.com/oss/python/langchain/human-in-the-loop | GoWell's HITL approves *plan steps*, not tool calls; no side-effecting tools exist (no booking) | Not needed now |
| Structured output (`ProviderStrategy`) | https://docs.langchain.com/oss/python/langchain/structured-output | Used by all agents | Already adopted |
| Guardrails | https://docs.langchain.com/oss/python/langchain/guardrails | GoWell's guards are deterministic code (budget, recovery, finalize binding) | Deterministic guards remain the authority |
| Deep Agents: "agent harness for complex, multi-step work": planning (todos), virtual filesystem, subagents in isolated context, memory, skills; built on LangChain/LangGraph; managed or SDK | https://docs.langchain.com/oss/python/deepagents/overview | GoWell's tasks are a fixed 3-step plan with approvals; no open-ended exploration | **Defer**. Borrow only ideas (context isolation already exists per department) |
| LangSmith: offline evaluations on datasets with reference outputs; online evaluations for production; agent trajectory examples; LLM-as-judge | https://docs.langchain.com/langsmith/evaluation-concepts | Maps to the Agent Evaluation Framework (this folder) | Optional later; local evaluation is sufficient for the portfolio |
| LangSmith masking: rule-based masking, secret redaction, third-party anonymisers, per-request redaction | https://docs.langchain.com/langsmith/mask-inputs-outputs ; https://docs.langchain.com/langsmith/redact-secrets | Traces would contain profile and medical context; external transfer | If ever adopted: synthetic data only + masking; owner decision |
| LangSmith cost tracking | https://docs.langchain.com/langsmith/cost-tracking | GoWell already records tokens per run (`callbacks.py` RunReportHandler: `input_tokens`, `output_tokens`, per-node `ms`) | Local run reports suffice now |

## Comparison

| Technology | Primary responsibility | Relevant GoWell MY use | Adoption decision |
|---|---|---|---|
| LangChain | Agent loop, tools, structured output, middleware | Department planners (`create_agent`, limits, summarisation) | Adopted; keep |
| LangGraph | Stateful graph, checkpoints, interrupts, streaming | The workflow, HITL pauses, PostgreSQL checkpoints | Adopted; plan R8 (`interrupt()`) and owner-keyed threads |
| LangSmith | Tracing, datasets, evaluations, monitoring | Future trace/eval store | Deferred (privacy, credentials, no live runs yet) |
| Deep Agents | General agent harness (planning, filesystem, subagents, memory, skills) | None required by the current task shape | Deferred; not a replacement |

Limits: pages were read through targeted extracts, not end to end; API reference pages were not read.
