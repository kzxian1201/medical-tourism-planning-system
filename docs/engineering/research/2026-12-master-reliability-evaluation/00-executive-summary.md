# 00 — Executive summary: Master Reliability, Multi-Model and Evaluation Sprint (2026-12-03)

**Decision:** ENGINEERING-CLOSED — LIVE VALIDATION PENDING OWNER AUTHORIZATION (doc 12).

**Constraints held:**
- No live model or API calls, no Firebase, no deployment, no commit, no push.
- README and frontend sources unchanged.

## What changed

- **Runtime model fallback** is now *wired* into the medical and logistics planner attempts (`graph/runtime_fallback.py`).
  - It stays within the OD-4 budget: 3 attempts, at most 1 switch, on attempt 3, after an infrastructure failure, and only to a model VERIFIED for the role.
  - It never switches on semantic, business or safety outcomes. The switch is recorded in the ledger, the decision trace and the run report.
  - No model is VERIFIED today, so in practice every attempt still uses the primary. This is stated, not hidden.
- **Registry:** each model now has a per-role summary status (VERIFIED, PARTIALLY_VERIFIED, NOT_VERIFIED, UNSUPPORTED or DEPRECATED) and an official provider stage. The registry is exported as a manifest.
- **LangSmith:** upgraded from 0.6.6 to **0.8.18**. That is the lowest release outside all four pip advisory ranges, and it adds no new transitive packages.
- **External tracing:** now behind a five-condition gate and a redacting client. It is stricter than before, when `GOCARE_TRACING=1` alone sent unredacted traces.
- **Cost accounting:** a dated, owner-set pricing registry with price provenance. Run reports distinguish provider-reported from missing usage, and estimated cost from the provider-reported cost, which is always NOT_AVAILABLE. They also gain time-to-first-token. CostGuard reads the new format.
- **Evaluation:**
  - RAG comparison at k=3 and k=5; it reproduces the frozen benchmark.
  - Agent and system evaluation mapped to the sprint categories and invariants, with no coverage gaps.
  - Independent judge validation v2: structured schema, blind LLM-judge path, deterministic-first combination, live mode guarded.
  - Repeatable mock performance benchmark.

## Results (all offline)

| Area | Result | Kind |
|---|---|---|
| Backend full suite | 3341 passed / 16 skipped / 0 failed | TESTED OFFLINE |
| Frontend | 340/340; tsc 0 errors; production build OK; contract check OK | TESTED OFFLINE |
| RAG (natural-language queries, k=3) | Hybrid nDCG 0.918 > dense 0.850 > BM25 0.785 > keyword 0.000 (keyword returns nothing on natural-language questions) | MEASURED OFFLINE |
| Agent scenarios | 16/16; all 14 categories covered | MOCK integration |
| Whole system | 14/14 (13 PASS + 1 confirmed limitation); 12/12 invariants | MOCK integration |
| Independent judge validation | Reference judge 14/14; mock-LLM accounting verified | SYNTHETIC, author-labelled |
| Mock journey latency | p50 332 ms / p95 375 ms (n=30) | MOCK |
| Live model, tokens, cost, TTFT, external tracing, browser E2E | NOT AVAILABLE | BLOCKED PENDING AUTHORIZATION |

## Document index

| Doc | Topic |
|---|---|
| 01 | Baseline and scope |
| 02 | Registry and compatibility |
| 03 | Fallback and reliability |
| 04 | LangSmith and observability |
| 05 | RAG evaluation |
| 06 | Agent evaluation |
| 07 | Independent evaluation |
| 08 | Whole-system evaluation |
| 09 | Performance, tokens and cost |
| 10 | Regression results |
| 11 | Known limitations |
| 12 | Closure decision and owner actions |

Manifests are in `manifests/`.
