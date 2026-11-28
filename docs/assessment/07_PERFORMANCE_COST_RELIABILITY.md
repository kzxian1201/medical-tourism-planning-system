# 07 — Performance, Cost and Reliability

**Principle:** only what was observed is reported. No live model ran, so **every LLM latency, token and cost figure is UNAVAILABLE**. Demo-mode timings measure orchestration overhead with scripted models. They are not product latency.

## 1. What was measured (2026-11-28)

### 1.1 End-to-end orchestration (demo mode, scripted models, stub tools; real FastAPI app and LangGraph)

Source: `artifacts/demo/replay-20261128/capture/*.json` (12 graph runs across 6 scenarios).

| Metric | Value | Caveat |
|---|---|---|
| Per-step run duration, p50 | **10 ms** | Scripted models answer instantly. This is system overhead only. |
| Per-step run duration, max (≈ p95 at n = 12) | **18 ms** | |
| Failure rate | 0 of 12 graph runs errored. Outcomes: 10 pauses (6 `medical_plans`, 3 `travel_arrangements`, 1 `travel_logistics`), 1 `plan_finalized` and 1 `blocked`. Another 3 steps were refused before any graph run (invalid choice at a pause). Every outcome was the expected one. | Expected *stops* count as success |
| Workflow duration (normal journey, 4 steps) | 16 + 14 + 3 + 18 ms ≈ 51 ms of overhead | Excludes the user's think time |

### 1.2 Retrieval

| Metric | Value | Source |
|---|---|---|
| R0 runtime KB lookup, median latency | 7.5 ms/query (synthetic corpus, temp SQLite copy) | `05A` |
| Alternative methods, median | S1 0.11 ms, H1 0.57 ms | `05A` |
| K | 3 (runtime) | `medical_knowledge_base_tool.py` |
| N (after reranking) | n/a (no reranker) | |
| Peak Python heap, RAG method run | 29 MB | `rag_method_v2_2026-11-28_synthetic.json` |

### 1.3 Test-suite reliability (an indicator of determinism)

The backend suite has 2,903 passing tests and 0 flaky failures in this run. The agent eval v2.0.1 rows are identical to 23 Nov, and the RAG method repeats are identical (3/3).

## 2. What is instrumented but not measurable without a live run

The run report (`callbacks.py`, `decision_trace.py`; enabled by `GOCARE_RUN_REPORTS`) records, per run:

| Category | Fields recorded by code | Measured today? |
|---|---|---|
| Node | chain start, end and error per node path; department attribution | Demo only (overhead) |
| LLM | model name per call, call count, input and output tokens (`usage_metadata`), duration; call cap; cost guard (pre-dispatch worst-case bound) | **UNAVAILABLE**: 0 live calls |
| Tools | tool name, duration, error | Stub tools only |
| Cost | `cost_summary` with the official price table (prices ≤ 0 are rejected, C6) | **UNAVAILABLE**: no authorised price table |

| Metric requested | Status |
|---|---|
| End-to-end latency p50 / p95 (live) | UNAVAILABLE |
| Model identifier and version | Configured defaults only (`gemini-3.7-flash`, `gemini-3.5-flash-lite`); **not confirmed** (EXT-07) |
| Input and output tokens, calls, latency | UNAVAILABLE (instrumented) |
| Cost per run, per successful task, per stage | UNAVAILABLE (instrumented; needs the price table) |
| Retry count | Instrumented (retry ledger, `retry_budget.py`); 0 retries in demo runs |

## 3. Context-management assessment (design review)

| Layer | Current design | Assessment |
|---|---|---|
| System context | One prompt file per planner (`prompt/*.txt`), with prompt integrity tests (C7) | Good. There is no injection guidance (PG-37). |
| Conversation context | Each department gets one composed `HumanMessage` (request + profile JSON), not the full chat transcript | Good separation |
| Agent state vs transcript | LangGraph `AgentState` carries typed fields (options, selections, verdicts); the user-visible transcript lives in the frontend | **Separated** (good) |
| RAG context | KB tool results are returned as tool messages, at most 3 records | Small. No deduplication is needed at K = 3. |
| Tool context and normalization | `tool_outputs.py`, Pydantic models | Good (tested) |
| **Selective context injection** | Logistics extracts only the accessibility needs. The **travel planner receives the full profile JSON** (`travel_subgraph.py:87`; only the identity fields are excluded), **including medical history and allergies**, which flight and hotel planning don't need. The medical planner also receives the full profile (it needs most of it). | **Gap** (data minimisation, `G-P2-04`) |
| Context budget monitoring | The cost guard bounds the worst case per call (input tokens are estimated before dispatch) | Present |
| Conversation summarisation | `ENABLE_MODEL_SUMMARIZATION` (default on; trigger 10,000 tokens) wires `SummarizationMiddleware` into the planners, and each summary call counts against the caps | Present. Its effect has not been measured. |
| Dynamic K / N | Fixed K = 3 | Adequate for the current KB |
| Model routing | Static per role (planner, verifier, curator, auditor) | Adequate |
| Dedicated intent model / JEV | Not present. The intent check is deterministic. | **Not justified**: no measured bottleneck |

## 4. Optimization decision

| Metric | Baseline | Candidate | Difference | Quality impact | Decision |
|---|---|---|---|---|---|
| Planner input tokens | unknown (no live run) | Selective profile for the travel planner | not measurable | Positive for privacy; constraint preservation must be re-tested | **Defer**: measure after a live baseline exists |
| Retrieval | R0 | S1 / H1 | +0.48–0.50 R@3 on synthetic data | Abstention drops from 14/17 to 0–5/17 | **Reject for now** (`05A`) |
| Summarisation | on | off | not measured | unknown | **No change** |

No optimisation was applied. No controlled live baseline exists, so a change can't be shown to keep task success and constraint preservation intact.
