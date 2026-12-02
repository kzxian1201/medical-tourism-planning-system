# Cost and performance

| Field | Value |
|---|---|
| Evaluation date | 2026-12-02 |
| Code baseline | branch `overhaul/2026-11`, HEAD `c20b21c` plus the uncommitted working tree recorded in `CHANGE_MANIFEST.json` |
| Evidence class | OFFLINE_BENCHMARK (retrieval) + HISTORICAL_RECORDED_OUTPUT (live) |


## Retrieval (this cycle, runtime KB copy, whole tool call)

| Method | n | p50 ms | p95 ms | max ms |
|---|---|---|---|---|
| keyword | 340 | 10.965 | 13.51 | 64.38 |
| bm25 | 340 | 11.605 | 14.248 | 66.009 |
| dense | 340 | 11.663 | 14.873 | 24.414 |
| hybrid | 340 | 11.937 | 15.638 | 88.043 |

Dense/hybrid exclude encoding: query encode p50 3.4 ms; document encode per lookup as
implemented up to 579.99 ms; model load 146.9 ms;
process peak 306.7 MiB. Retrieval cost per query: USD 0 (local).

## Model (historical, 1 Dec, gemini-3.5-flash-lite) - not comparable with retrieval latency

| Measure | Value |
|---|---|
| L-B end-to-end request latency | p50 1252.1 ms, p95 6996.5 ms (n = 59) |
| L-A planner model-call latency (derived, ER-C1) | p50 1335 ms, p95 1891 ms, max 2713 ms (n = 33) |
| L-A input tokens per planner call | p50 2914 |
| Cost | list-price accounting USD 0.53 for all 1 Dec parts; **billed USD 0** (free tier) |
| Full-journey latency / tokens / cost per successful scenario | **NOT EVALUATED** (no journey completed) |

## Backend regression run time

3076 passed / 0 failed / 16 skipped (234.9 s).
