# 20 — Second sprint: readiness classification and owner actions (2026-12-04)

## Decision

**SUBSTANTIALLY_COMPLETE_WITH_EXTERNAL_BLOCKERS.** Every internal engineering item is done and tested. What remains depends on:
- provider quota and access (Gemini quota, flight API);
- owner data decisions (no record is LIVE_APPROVED);
- committing, which is forbidden in this sprint, so CI has not run.

## Readiness per dimension (Phase O)

| Dimension | Status | Evidence |
|---|---|---|
| Staged / live data architecture | **IMPLEMENTED_AND_TESTED** | doc 16; lifecycle tests 31 |
| Runtime data governance | **IMPLEMENTED_AND_TESTED** (0 LIVE_APPROVED by design) | register v1.1 |
| Frontend data gate | **IMPLEMENTED_AND_TESTED** | 4 frontend tests |
| Output safety | **IMPLEMENTED_WITH_LIMITATIONS** (exact names only; restricted providers labelled, not withheld) | doc 16 §7 |
| Flight search | **BLOCKED_EXTERNAL** (plan, overage and data rights unknown; no test-mode account) | doc 17 §3 |
| Web search | **LIVE_VERIFIED** (function) **with relevance caveats** | doc 17 §5 |
| Browser retrieval | **LIVE_VERIFIED_ISOLATED**, **not integrated** (ADOPT_CONDITIONALLY) | doc 17 §4 |
| Currency | **LIVE_VERIFIED**; provenance added | doc 17 §5 |
| MCP adoption | **CONDITIONAL** (fetch only; search rejected; flight deferred) | doc 17 §7 |
| Primary model, gemini-3.8-flash | **LIVE_BLOCKED_BY_PROVIDER** (0/27; 503/504/429) | doc 18 §2 |
| Secondary model, gemini-3.6-flash | **LIVE_PARTIAL** (22/27; tools and structured output work; no plan options under a zero-eligible KB; quota) | doc 18 §2 |
| Runtime fallback | **INACTIVE** (no model VERIFIED); offline failure injection tested | doc 18 §2 |
| Independent Judge | **LIVE_EXECUTED** (13/14; 0 false acceptance); human review NOT PERFORMED | doc 18 §3 |
| LangSmith | **EXTERNAL_VERIFIED** (redaction, one synthetic journey) | doc 18 §4 |
| Live E2E | **PARTIAL** (no live itinerary completed) | doc 18 §5 |
| Latency / tokens / cost | **MEASURED** (B p50 20.2 s; total ≈ USD 1.70 guard-charged, ≈ 0.12 usage) | `live_summary_2026-12-04.json` |
| Regression | **PASS** (BE 3,531/0/16; FE 344; tsc, build and types OK) | doc 19 |
| CI | **NOT_RUN** (nothing committed) | — |
| Production readiness | **NOT_READY** | live KB empty; flight blocked; models unverified; Postgres skips |

## Owner-action matrix

| Area | Current state | Owner action | Unblocks |
|---|---|---|---|
| Staged/Live data | 0 LIVE_APPROVED | Approve per-record evidence and rights through the promotion block (method `owner_approval` or `human_review`), or accept an empty live KB for the demo | Live retrieval and catalogue |
| Runtime data governance | Policy 2.1 | Review the eight promotion checks and the 365-day freshness window | Promotion |
| Frontend data gate | Fixed | Confirm removing the two provider-specific accessibility options is acceptable | — |
| Output safety | Restricted providers labelled | O-3: label or withhold Gleneagles; approve any alias list | Stricter output |
| Flight search | BLOCKED | Confirm the RapidAPI plan (hard limit vs overage) and data rights, or provide a Duffel test token | Flight live test |
| Web search | Verified | Approve query-time medical-domain allow and deny lists | Search quality |
| Browser retrieval | Not wired | Approve a domain allow-list and adding the MCP `fetch` runtime dependency | Page retrieval |
| MCP adoption | Conditional | Accept the per-tool policy | — |
| Primary model | Blocked by provider | Raise the quota or tier of the **test** Gemini project; re-run A | Primary verification |
| Secondary model | Partial | Same as above; decide whether abstention under an empty KB is a correct outcome | Secondary verification |
| Runtime fallback | Inactive | None until both models verify | Fallback activation |
| Independent Judge | Executed | Arrange an independent human review of the labels (K-1) | Judge validity |
| LangSmith | Verified | Decide on retention and project policy for real traces | Production tracing |
| Live E2E | Partial | Quota, plus live data or abstention acceptance, plus flight access | Full journey |
| Latency/Token/Cost | Measured | Set the production latency SLO and cost cap | Capacity planning |
| Regression | Pass | Provide a throwaway Postgres for the 15 skips | Persistence coverage |
| CI | Not run | Review the uncommitted diff, then commit and push | CI |
| Production readiness | Not ready | All of the above | — |
| Operations | — | Add `open.er-api.com` to any existing `EXTERNAL_TOOLS_ALLOW` | Live currency |
