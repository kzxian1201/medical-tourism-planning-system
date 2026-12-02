# Final engineering readiness

| Field | Value |
|---|---|
| Evaluation date | 2026-12-02 |
| Code baseline | branch `overhaul/2026-11`, HEAD `c20b21c` plus the uncommitted working tree recorded in `CHANGE_MANIFEST.json` |
| Evidence class | Classification |


| Area | Verdict |
|---|---|
| Ground Truth | **PASS WITH LIMITATIONS** |
| Offline Retrieval | **PASS WITH LIMITATIONS** |
| Runtime Retrieval | **PASS WITH LIMITATIONS** |
| Dense Runtime | **NOT IMPLEMENTED** |
| Hybrid Runtime | **NOT IMPLEMENTED** |
| Planner Query Provenance | **BLOCKED** |
| Live LLM | **NOT EVALUATED (this cycle; budget gate) - historical 1 Dec results PASS WITH LIMITATIONS** |
| Agent Workflow | **PASS WITH LIMITATIONS** |
| End-to-End | **BLOCKED (signed-in journeys; no synthetic credentials) - signed-out/demo PASS WITH LIMITATIONS** |
| Safety | **PASS WITH LIMITATIONS** |
| Cost and Performance | **PASS WITH LIMITATIONS (retrieval measured; live per-call latency historical only)** |
| Production Readiness | **NOT READY** |

## Verified now

- Retrieval on the runtime KB through the real tool for 4 methods (offline; dense via precomputed vectors).
- Node-level workflow sequences for 12 scenarios, 12 matching the declared expectation.
- Backend regression: 3076 passed / 0 failed / 16 skipped (234.9 s).
- Ground-truth hashes unchanged.

## Partially verified

- Planner-to-retrieval path (real agent and tool, scripted model).
- Grounded answers and clinical declines (live, 1 Dec, small n).
- Authentication (signed-out browser tests, API tests).

## Unverified

- Real planner query text; live tool selection after the category fix; any complete live journey; live HITL;
  full-journey latency and cost; the configured planner model.

## Blocked by credentials or human review

- Signed-in browser journeys (synthetic account); domain review of every dataset; live runs (budget approval).

## Requires engineering

- IC-1 (and IC-2 or acceptance) before enabling bm25; P1-N1 persistence before any pilot.

## Must not be claimed

- That the live agent plans successfully end to end; that hybrid/dense RAG runs in production; that BM25 is proven
  better than hybrid; that datasets are human-validated; any clinical suitability; any production readiness.

## Can be claimed (with the stated evidence class)

- A deterministic, tested LangGraph workflow with approval pauses, fail-closed retries, a clinical-boundary gate and
  honest strategy fallback.
- A reproducible retrieval evaluation on two corpora showing keyword's failure on natural phrasings and the
  statistical indistinguishability of BM25 / dense / hybrid at this scale, plus a costed architecture decision.
- Controlled demonstration: **ready in demo mode with disclosure** (scripted/demo data; no live claim).
- Production: **NOT READY**.
