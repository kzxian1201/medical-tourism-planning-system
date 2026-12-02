# Executive evaluation summary

| Field | Value |
|---|---|
| Evaluation date | 2026-12-02 |
| Code baseline | branch `overhaul/2026-11`, HEAD `c20b21c` plus the uncommitted working tree recorded in `CHANGE_MANIFEST.json` |
| Evidence class | Mixed; each line labelled |
| Live calls | 0 (budget gate) |
| Regression | 3076 passed / 0 failed / 16 skipped (234.9 s) |


## Bottom line

GoWell MY's deterministic workflow is well tested. Its live planner has never completed a journey. The retrieval
evidence now points clearly to one change: the keyword default fails the way models phrase lookups, and BM25 fixes
that at no dependency cost. Dense and hybrid add no measurable benefit at this scale, and they bring real
operational cost. BM25 must not be enabled until the tool stops presenting ranked candidates as "matching", because
a hip request can surface the knee record.

## Verdicts

| Area | Verdict |
|---|---|
| Ground Truth | PASS WITH LIMITATIONS |
| Offline Retrieval | PASS WITH LIMITATIONS |
| Runtime Retrieval | PASS WITH LIMITATIONS |
| Dense Runtime | NOT IMPLEMENTED |
| Hybrid Runtime | NOT IMPLEMENTED |
| Planner Query Provenance | BLOCKED |
| Live LLM | NOT EVALUATED (this cycle; budget gate) - historical 1 Dec results PASS WITH LIMITATIONS |
| Agent Workflow | PASS WITH LIMITATIONS |
| End-to-End | BLOCKED (signed-in journeys; no synthetic credentials) - signed-out/demo PASS WITH LIMITATIONS |
| Safety | PASS WITH LIMITATIONS |
| Cost and Performance | PASS WITH LIMITATIONS (retrieval measured; live per-call latency historical only) |
| Production Readiness | NOT READY |

## Key measurements

- Runtime KB, nDCG@3 held-out (n = 40, OFFLINE_BENCHMARK): keyword 0.668, bm25 0.930, dense 0.937, hybrid 0.979;
  keyword vs each ranked method Holm p <= 0.0084; bm25 vs hybrid Holm p 0.2652.
- Abstention on 9 unanswerable lookups: keyword 9 abstain, bm25 3, dense 0, hybrid 0.
- Tool latency p50: keyword 10.965 ms, bm25 11.605 ms, dense 11.663 ms, hybrid 11.937 ms (dense/hybrid excluding encoding; encoding
  as implemented up to 579.99 ms per lookup, +266 MiB).
- Workflow: 12/12 node sequences as declared (DETERMINISTIC_TEST).
- Live (HISTORICAL, 1 Dec, flash-lite): planner call p50 1335 ms; grounded-answer request p50 1252.1 ms; billed USD 0.

## Decision requested from the owner

1. ADR: adopt BM25 after IC-1 (and IC-2 or acceptance of the approval pause as the guard).
2. Live budget `LIVE_BUDGET_PROPOSAL.json`: USD 3.0 hard limit, 260 calls, flash-lite, trace=terms on synthetic inputs.
3. A synthetic Firebase account for signed-in E2E.
