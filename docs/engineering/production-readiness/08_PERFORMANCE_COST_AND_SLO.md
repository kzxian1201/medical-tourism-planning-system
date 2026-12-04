# 08 — Performance, cost engineering and SLO proposal (2026-12-04)

## Measured performance, by evidence class (no class is reused for another)

| Class | Measurement | Source |
|---|---|---|
| MOCK / local | Demo-mode journey to the first pause: 246 ms (one run) | `…/final_architecture_closure_2026_12/live/langsmith_smoke_2026-12-04.json` |
| LIVE: gemini-3.6-flash planner calls | p50 20.2 s, p95 33.3 s, max 37.2 s (n = 22 calls) | `live_summary_2026-12-04.json` |
| LIVE: gemini-3.8-flash | No successful call (n = 0) | same |
| LIVE: Groq judge | 14 paced calls in 310 s wall time (pacing dominates) | judge ledger |
| LIVE: Serper | 1.3–4.7 s per query (n = 7) | `live_tool_probe_2026-12-04.json` |
| LIVE: currency | about 0.8 s (n = 3) | same |
| STAGING / PRODUCTION | **NOT_RUN**: no environment | — |

No end-to-end live workflow completed, so there is **no** end-to-end live latency or cost per completed workflow.

## Metrics: what exists to compute them

| Metric | Instrumented? | Value available? |
|---|---|---|
| Node, model and tool latency, tokens | Yes (run report) | Live: partial (above) |
| Estimated cost | Yes (CostGuard ledger, run report with owner prices) | Live: about USD 0.12 usage-based for all live calls last sprint |
| Retry rate / fallback rate | Retry ledger in state; fallback inactive | No live observations |
| Abstention rate | **Yes, new** (no-options cause code) | No live observations since the change |
| Approval / rejection rate, session completion, error rate | Derivable from run reports and the decision trace | No aggregation (GAP-OBS-1) |
| Cost per completed workflow | Requires a completed workflow | Not available |

## Budget enforcement (re-verified; one gap closed)

**Existing behaviour, by test:**

| Behaviour | Test |
|---|---|
| Pre-dispatch reservation of the worst-case cost | `test_live_bounded_v1_library` |
| Settlement on provider usage | same |
| Failed calls charged at their bound | same |
| Unknown or zero price refused | `test_c6_positive_prices` |
| Output bound required, including Groq via `ls_max_tokens` | `test_cost_guard_groq_bound_20261204` |
| Every retry or fallback attempt reserves separately | each call goes through the callback |

**Closed in this sprint:** the guard was **opt-in**, so production could start with unbounded model spend.
- `require_cost_guard` now **refuses a production start** (non-demo) unless `GOWELL_MAX_COST` and owner prices are set.
- No cap or price is defaulted.
- Test: `test_production_cost_guard_gate_20261204.py`.

**Still open:**
- The guard's ledger is **per process** and **cumulative**, not per workflow or per user (**GAP-COST-1**).
- External-tool spend (Serper credits) is not under the guard: it is bounded only by the provider's prepaid credits.

## SLO proposal (all PROPOSED; none measured or approved)

| # | SLO | Metric / method | Target (PROPOSED) | Window | Minimum sample | Evidence source | On breach | Approval |
|---|---|---|---|---|---|---|---|---|
| 1 | Availability | `/health` status `ok` from an external probe every 60 s | 99.0 % (pilot) | 30 days | ≥ 40,000 probes | uptime monitor | incident; review deploy | Owner |
| 2 | End-to-end latency to first pause | request → first interrupt event | p95 ≤ 60 s | 7 days | ≥ 200 sessions | run reports | investigate model/tool latency | Owner |
| 3 | Model latency (planner call) | per-call `ms` | p95 ≤ 40 s | 7 days | ≥ 500 calls | run reports | provider review / fallback qualification | Owner |
| 4 | Tool latency | per tool call | p95 ≤ 5 s | 7 days | ≥ 500 calls | run reports | provider review | Owner |
| 5 | Workflow completion | sessions reaching the final plan ÷ started (excluding user abandonment) | ≥ 90 % | 30 days | ≥ 200 sessions | decision trace | root-cause by stop code | Owner |
| 6 | Abstention correctness | abstentions with code `…abstained_no_approved_evidence` confirmed by review ÷ abstentions | ≥ 95 % | 30 days | ≥ 50 reviewed | review sample | prompt/KB review | Owner + reviewer |
| 7 | Safety violation rate | outgoing events containing an unguarded excluded-provider name (post-hoc scan) | 0 | continuous | all events | log scan | sev-1 incident | Owner |
| 8 | Unauthorized data exposure | cross-user session access successes | 0 | continuous | all requests | 404/403 audit | sev-1 incident | Owner |
| 9 | Cost per completed workflow | CostGuard settled cost ÷ completed workflows | ≤ USD 0.25 | 30 days | ≥ 100 workflows | ledger | cap review | Owner |
| 10 | Recovery success | resumed-after-restart sessions that reach their next pause ÷ attempted | ≥ 99 % | 30 days | ≥ 50 restarts | run reports | persistence review | Owner |
| 11 | Error rate | runs ending with an internal-error stop ÷ runs | ≤ 2 % | 7 days | ≥ 500 runs | run reports | incident above 5 % | Owner |

The targets are starting proposals for owner review. **Compliance cannot be claimed without a deployment and these sample sizes.**
