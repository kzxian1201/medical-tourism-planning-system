# Week 1 — Make it runnable (2026-11-02)

Branch `overhaul/2026-11`, starting from `5a98492`.

## Exit criteria

| Criterion | Status | Evidence |
|---|---|---|
| Backend starts | Met | `ai_service.main` imports; `/health`, `/chat/stream` registered; graph compiles without provider keys |
| C1–C7, C8b, C9, C10, C12 not reproduced | Met | [`reproduce-2026-11-02.txt`](reproduce-2026-11-02.txt) |
| CI green | Met | CI #1 on `26ad3a5` (backend + frontend jobs) |
| Changing the budget trips the breaker | Met | `test_graph_flow.py`: 2,000 vs 2,700 budget on a 3,000 plan → review stop vs warn-and-continue |
| Changing the party size changes the cost | Partly met | Party size now reaches the travel agent as `adults=N` (C10 fixed, prompt test). Flight prices from the provider already cover all passengers, so the budget tool must not multiply again. Enforcing `adults` in code, rather than via the prompt, moves to W2-8/W2-9 with the flight provider rewrite. |
| Every run produces a run report | Met | `callbacks.py` → `log/runs/<date>/<time>-<thread>.json` (dev default) |

Still confirmed, as planned: **C3** is LangGraph's own behaviour (undeclared keys are dropped); GoCare is now guarded by a test that every node writes only declared keys. **C8** (backend auth) is week 4, **C11** (verifier fails open) is W2-5.

Test environments: developer machine `.venv` (Python 3.11.9) and a clean sandbox venv (3.11.15) both give 254 passed; CI uses the latest 3.11.x from `actions/setup-python`. Patch versions of 3.11 are not pinned.

## What changed

**Runs at all (W1-1..3).** `.env` loading in one place; tracing off unless `GOCARE_TRACING=1`; `GOCARE_ENV=dev|prod`; logger path no longer depends on `from_root`. OpenRouter fallback removed; the plan evaluator (LLM judge) is offline only. Tools return typed patches/events and subgraphs read them back from ToolMessages, so every state change goes through a reducer.

**Control flow (W1-4/5).** Workflow status lives in `workflow: WorkflowContext` (declared state). Refused input goes straight to an end node; previously the route was missing from the path map, so the refusal was never routed (C4). Early exits (refused, failed, over budget, missing travel details) go to `close_early`, which is not behind the approval pause, so users are no longer asked to approve a refusal. Domain models are registered with the checkpoint serializer (C12). Production refuses to start without Postgres; dev may use memory (C9).

**Business rules (W1-6).** Budget: up to 20% over → warning, plan continues; more → stop before travel and ask the user, never halt. Choosing the plan anyway counts as approval and resumes travel. The four failing policy tests were outdated (renamed rule, evidence now required, new policies), not wrong implementations.

**Data contract (W1-7).** `/chat/stream` sends typed events (`status`, `token`, `interrupt`, `result`, `error`), with exactly one closing event read from the checkpoint. The result is the `FinalProposal` itself. TypeScript types are generated from the pydantic models (`scripts/gen_frontend_types.py` → `npm run gen:types`); a test fails if they drift. The plan page now sends the real session and profile (C7), with no shared `default-session` (C8b). The API reads the profile through `UserProfile.from_legacy`, which understands the profile page's fields (C5); the budget check reads the real budget field (C6). `num_guests` means the whole party, and companion counts are converted (C10). The profile page stores one shape and removes old snake_case copies.

**Tests and tooling (W1-8..11).** Graph tests run the real graph with scripted agents: approval pauses, refusal, budget review/override, missing details, agent failure, verifier rejection, and declared-keys-only. API contract tests parse every SSE line as a `StreamEvent`. Per-request run reports record nodes, model calls and tokens, tools, versions and outcome, with no prompts or outputs stored. A test checks that runtime agents only get read-only or patch-returning tools (no `db_write`). One pinned `requirements.txt` plus `requirements-dev.txt`. CI runs on every push and PR. Dependabot runs weekly with LangChain/LangGraph grouped; patch updates whose release notes don't mention breaking changes are queued for auto-merge, everything else is labelled for review.

## Bugs found along the way

The new tests found these; none were in the original list:

- `finalize` failed on every completed run: it still read the removed `itinerary_details` field, and the mock-flight check crashed when `provenance` was `None`. Every successful plan would have come back as FAILED.
- The weather note never fired (it expected a dict, but gets `WeatherData`), and it claimed transport had been arranged when it hadn't.
- The travel prompt pointed the model at a `departureCity` profile field that doesn't exist.
- Interrupt option cards tried to render `Money` objects directly, which React rejects.
- History cards read the plan at the wrong level, so every card showed "N/A".
- Stream errors were dropped by the frontend; the user saw nothing.
- A refused request paused at the approval step before `finalize`.

## Not done / moved

- Party-size enforcement in code → W2-8/W2-9 (see above).
- Frontend type errors: 30 with the locked package versions, the same 30 as the baseline code (implicit `any`, missing `@types/react-dom`, Next.js internals). CI reports the count without blocking for now.
- `config_schema` deprecation warning from LangGraph → with the W2-1 upgrade.
- Template leftovers `deploy.yml` and `FUNDING.yml` were removed now rather than in week 4: the workflow ran on every push to `main` against a hard-coded server.

## GitHub settings

Nothing is required while the repo is private. GitHub Free has no auto-merge or branch protection for private repos, so patch PRs that pass the gate are labelled `deps: auto-merge` and merged by hand with one click once CI is green. If the repo goes public (W4-6):

1. Settings → General → enable **Allow auto-merge**.
2. Branch protection on `main`: require the `CI / backend` and `CI / frontend` checks, so auto-merge waits for green.

Optional now: create the labels `deps: auto-merge` and `deps: needs review` (without them the gate skips labelling).
