# 01 — Baseline and gap register (2026-12-04)

## Baseline (verified before any change)

| Item | Value |
|---|---|
| Branch / HEAD | `overhaul/2026-11` @ `1aea18b` |
| Staged | nothing |
| Working tree | 41 modified, 45 untracked (earlier sprints' uncommitted work) |
| Previous evidence package | `docs/engineering/research/2026-12-final-closure/MANIFEST.sha256`: 119/119 hashes verified |
| Free RAM | 4.98 GB (gate: ≥ 3 GB) |
| Previous regression | BE 3,531/0/16; FE 344/344; tsc 0; build OK; types OK. Historical until reproduced (doc 09). |

## Gap register

Machine-readable copy: `gap_register.json`.

| ID | Area | Existing implementation | Gap | Pri | Action taken / needed | Acceptance criterion | Class | Status |
|---|---|---|---|---|---|---|---|---|
| GAP-SAFE-1 | Output safety | Exact whole-word KPJ/Gleneagles sets | Variants ("Glen Eagles", "K.P.J.") bypassed | P0 | Unified normalised matcher on every path | Variants caught, no false positives (tested) | UNIT/INTEGRATION | PASS |
| GAP-SAFE-2 | Output safety | Restricted label on medical options only | Travel, logistics, final plan, links unguarded | P0 | `guard_output` on every SSE event | Free text, structured accommodation and logistics options labelled; links replaced (bare, embedded, unrelated kept) (tested) | INTEGRATION | PASS |
| GAP-SAFE-3 | Output safety | Per-event guard | Names split across tokens | P0 | `ProviderStreamGuard` in the stream loop | Split fragments caught (tested) | UNIT | PASS |
| GAP-SAFE-4 | Output safety | String values only | Name in a free-form key survives | P1 | Fail-closed post-check | Whole event withheld (tested) | UNIT | PASS |
| GAP-SAFE-5 | Output safety | — | Owner-approved aliases and paraphrases | P2 | Alias table (empty) needs evidence | — | — | BLOCKED (OD-PR-03) |
| GAP-PERS-0 | Persistence | Memory-only registry; Postgres start refused | No durable deployment possible | P0 | `PostgresSessionRegistry` + operator migration | Restart journey, isolation, rollback, concurrency on real PG (tested) | INTEGRATION | PASS |
| GAP-PERS-1 | Persistence | Per-process `RunManager` | Multi-worker unsafe | P1 | Cross-process run lock (not implemented) | — | STATIC | PARTIAL (single worker only) |
| GAP-PERS-2 | Persistence | 4 pre-auth Postgres tests | Fail against a real DB (stale contract) | P1 | Ported to the authenticated contract (`postgres_support.py`); assertions kept | Full PG run 3,639/0/1 | INTEGRATION | PASS |
| GAP-DATA-1 | Live data | 0 LIVE_APPROVED | Empty live KB | P0 | Promotion needs rights and human approval | ≥ 1 promoted record | STATIC | BLOCKED (OA-06) |
| GAP-DATA-2 | Freshness | 365 days for all | Too long for prices | P2 | Owner decision | — | STATIC | BLOCKED (OD-PR-02) |
| GAP-MODEL-1 | Primary model | gemini-3.8-flash | 0/27 live (503/504/429) | P0 | Quota (owner); no re-spend | Live A run succeeds | LIVE | BLOCKED (OA-03) |
| GAP-MODEL-2 | Empty plans | One NO_OPTIONS failure | Abstention vs defect indistinguishable | P0 | `no_options_cause` codes | Codes on real graph (tested) | INTEGRATION | PASS |
| GAP-MODEL-3 | Planning quality | — | No successful live plan | P0 | Needs GAP-MODEL-1 and GAP-DATA-1 | — | LIVE | BLOCKED |
| GAP-FB-1 | Fallback | Inactive; no VERIFIED candidate | — | — | Kept inactive (correct) | No candidate for any role (verified) | STATIC/UNIT | PASS |
| GAP-JUDGE-1 | Judge | Live 13/14 | No human review | P1 | Owner | — | LIVE | BLOCKED (OA-04) |
| GAP-TOOL-1 | Web search | Provider success = success | Irrelevant results count as SUCCESS | P1 | `assess_relevance` | Live nonsense query → LOW_RELEVANCE (tested) | UNIT on LIVE evidence | PASS |
| GAP-TOOL-2 | Tool contract | Contract beside the tools | Not on the planner runtime path | P2 | Wiring changes prompts (out of scope) | — | STATIC | PARTIAL |
| GAP-TOOL-3 | Flight | Third-party listing | No authorised provider | P1 | Owner | — | — | BLOCKED (OA-05) |
| GAP-TOOL-4 | MCP fetch | Isolated, live-tested | Not wired; DNS rebinding untested | P2 | Owner allow-list | — | LIVE (isolated) | PARTIAL |
| GAP-COST-0 | Cost | Guard opt-in | Production could run with unbounded spend | P0 | `require_cost_guard` refuses a production start | Gate tested | UNIT | PASS |
| GAP-COST-1 | Cost | Process-wide ledger | No per-workflow or per-user cap | P1 | Not implemented | — | STATIC | PARTIAL |
| GAP-SEC-1 | Abuse | One run per session | No rate limiting | P1 | Edge/gateway (owner) | — | STATIC | BLOCKED (OD-PR-10) |
| GAP-PRIV-1 | Privacy | Soft delete | Checkpoints never purged | P1 | Needs a retention decision | — | STATIC | BLOCKED (OD-PR-05) |
| GAP-PRIV-2 | Privacy | — | No operator access audit | P2 | Infrastructure | — | — | BLOCKED (OA-09) |
| GAP-OBS-1 | Observability | Per-run JSON reports | No aggregation or metrics exporter | P1 | Not implemented | — | STATIC | PARTIAL |
| GAP-OBS-2 | Health | Graph component only | No store check | P1 | `session_store` component | Tested; no detail leaks | UNIT | PASS |
| GAP-TEST-1 | Tests | Redaction boundary test | Flaky (random UUID) | P1 | Scrub ids/timestamps + negative control | Deterministic (tested) | UNIT | PASS |
| GAP-OPS-1 | Deployment | None | No container, staging, monitoring, backups | P0 | Owner hosting choice; runbook prepared | — | — | BLOCKED (OA-09) |
| GAP-CI-1 | CI | Workflow exists | Not run on this tree; no PG service | P0 | Committed and pushed; `backend-postgres` job added | GitHub Actions green on the release commit | CI | See release handover |
| GAP-REV-1 | Independent review | — | Security, privacy and clinical reviews | P0 | Owner | — | — | BLOCKED (OA-08) |
