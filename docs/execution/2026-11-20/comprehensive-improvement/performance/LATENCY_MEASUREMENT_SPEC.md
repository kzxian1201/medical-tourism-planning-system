# Latency measurement specification (PROPOSED; no live data yet)

| Metric | Definition | Source available today | Gap |
|---|---|---|---|
| Deterministic processing | wall time of nodes with no model call (guards, routing, finalize) | `RunReportHandler` node `ms` | — |
| Retrieval latency | KB tool call start → end | tool spans in run reports (`on_tool_start/end`) | — |
| LLM time-to-first-token | request sent → first token received | **not captured** (handler records start/end only) | add `on_llm_new_token` timestamp (needs approval: production code) |
| LLM generation duration | first token → end (or start → end if not streaming) | model-call spans start → end | split needs TTFT |
| Tool execution duration | per external tool (flights, weather, web) | tool spans | — |
| Verification duration | verifier model call(s) | model spans by node | label verifier calls explicitly |
| End-to-end per step | request received → SSE stream closed, per pause | `duration_ms` | excludes human wait by design |
| Retry overhead | time in failed attempts before success | OD-4 ledger counts attempts | add per-attempt timing |
| HITL wait | pause → next request | not system latency | report separately, never summed in |

Protocol (when authorised): fixed AE-01 journey, N ≥ 5 runs per configuration, report P50/P95 per node and
end-to-end, record model ids and prompt version (`PROMPT_VERSION`), never mix scripted and live runs.
