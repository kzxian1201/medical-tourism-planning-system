# Agent performance baseline

## Runtime pipeline (traced from source; only stages that exist)
| Stage | Exists? | Implementation |
|---|---|---|
| Request intake / streaming | yes | `main.py:711-744` `POST /chat/stream`, SSE via `astream_events(version="v2")` (`:727`) |
| Identity | **no** | client `user_id`, profile from `session_state` (`main.py:630-636`) |
| Decision parsing / resume validation | yes | `_select`, `_redo`, R3 (`main.py:450-571`) |
| Input guard | yes | `input_guard` node (`graph.py:397`) |
| Intent recognition | **no** | fixed graph; no classifier |
| Routing | yes, deterministic | `route_after_*` (`graph.py:325-383`) |
| Retrieval | yes | `medical_knowledge_base` tool: SQLite substring lookup, top 3 |
| Reranking | **no** | — |
| Context construction | yes | per-department prompt (`medical_subgraph.py`), verifier profile allow-list (`travel_subgraph.py:115-150`) |
| LLM generation | yes | `create_agent` planners (medical, travel, logistics) + verification agent; Gemini; Groq auditor |
| Tool invocation | yes | per-agent allow-lists; call-limit middleware |
| Validation / verification | yes | deterministic guards + `VerificationAgent` inside travel_dept; `check_travel_verified` in logistics |
| HITL interrupt / resume | yes | static `interrupt_before` (`graph.py:446-448`) |
| Finalization | yes | `finalize` / `close_early` nodes, output guard |
| Run reports | yes | `RunReportHandler` attached per request when `run_reports_enabled()` (`main.py:719`; on in dev, off in production unless `GOCARE_RUN_REPORTS`) |

## Existing measured data
| Data | Value | Class | What it is **not** |
|---|---|---|---|
| 17 run reports (`log/runs/2026-11-17/`) | duration median 7 ms, min 2, max 203; 0 model calls, 0 tool calls, 0 tokens; outcomes = interrupts only | MEASURED (scripted demo) | not agent end-to-end latency |
| RAG v1.1 KB tool latency | median 10-12 ms per case (laptop, with logging) | MEASURED | not production latency |
| Agent harness latency | local Python per architecture | MEASURED (stand-ins) | not model latency |
| LLM TTFT, generation time, tokens, cost | — | **NOT MEASURED** | — |

Conclusion: there is no basis yet for any latency or cost optimisation claim. The next measurable step is an
authorised live run (E-1) with run reports on.
