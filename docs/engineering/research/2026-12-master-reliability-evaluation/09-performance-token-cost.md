# 09 — Performance, tokens and cost

**Labels:** the measurement framework is IMPLEMENTED and TESTED OFFLINE. All figures below are **MOCK execution**: scripted agents, in process, no network. Live figures are **NOT AVAILABLE** and BLOCKED PENDING AUTHORIZATION.

## Framework

| Component | Measures | Where |
|---|---|---|
| Run report (per request) | node ms, tool ms, model-call ms, **TTFT** (new), provider-reported tokens, estimated cost with price provenance, retries, fallback | `callbacks.py` (doc 04) |
| Mock benchmark (repeatable) | 30 journeys: request latency per step, workflow latency, node and tool latency, cold vs warm | `ai_service/test/agentic/test_master_perf_benchmark_20261203.py`; output `master_eval_2026_12/results/perf_benchmark_mock.json` with `MASTER_EVAL_RESULTS_DIR` set |
| Retrieval latency | per method, per query, 3 repeats | doc 05 |
| SYS-01 | 30 successful journeys, p50 / p95 / max | `agent_system_*.json` |

**Rules the framework follows:**
- p95 is reported only when n ≥ 20; below that it is withheld with a warning.
- Missing tokens and costs are `NOT_AVAILABLE`, never 0.
- A cost is always labelled ESTIMATED, because no provider reports one.

## Mock results (2026-12-03, n = 30 journeys, one Windows machine)

| Measure | p50 ms | p95 ms | max ms |
|---|---|---|---|
| Whole journey (4 requests) | 332.2 | 375.5 | 423.3 |
| Request: medical | 90.4 | 94.4 | 94.5 |
| Request: travel | 91.4 | 94.4 | 110.4 |
| Request: logistics | 78.1 | 108.1 | 172.7 |
| Request: finalize | 78.8 | 95.6 | 108.1 |
| Node `medical_dept` (subgraph) | 28 | 34 | 39 |
| Node `medical_dept/planner` | 19 | 25 | 27 |
| Node `input_guard` / `output_guard` | 4 / 4 | 5 / 5 | 6 / 7 |
| Node `finalize` | 12 | 16 | 18 |
| Tool `calculate_budget_tool` | 9 | 12 | 13 |
| Retrieval (doc 05), BM25 per query | 0.26 | 0.35 | 0.56 |

- **Cold vs warm:** the first journey took 299 ms; the warm journeys had p50 333 ms (n=29). The process had already run other tests, so this is not a true cold start. A true cold start includes app start-up and is not measured.
- **Travel and logistics node latency:** not reported. These nodes end in a human-input pause (`GraphInterrupt`), so the run report has no end time for them (doc 04, limitation).
- **Retrieval:** in-process SQLite. There is no uncached or remote retrieval mode in this system.

## Tokens and cost

| Measure | Value |
|---|---|
| Model-call latency, TTFT, input/output/total tokens | NOT AVAILABLE (no model called) |
| Cost per call / workflow / successful scenario | NOT AVAILABLE (no model call; no prices configured) |
| Prior live reference (1 Dec, `gemini-3.5-flash-lite`, recorded elsewhere) | Input p50 2,938 tokens per call; output max 73; largest CostGuard bound 32,891 in / 8,192 out (`live_llm_preparation_2026_12/LIVE_EVALUATION_BUDGET.md`) |
| Planning-ceiling estimate for a live run | Calculated in `LIVE_EVALUATION_BUDGET.md` from 2 Dec official prices; CostGuard's cap is the binding stop. This is not an authorisation |

The mock latencies measure orchestration, guards, tools and API only. A live model adds seconds per call, and the latency budget is dominated by the provider.
