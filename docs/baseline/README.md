# Baseline: 2026-11-01

This folder records the state of GoCare before the November 2026 overhaul.
It exists so that every later improvement can be compared against a known,
reproducible starting point.

## Snapshot

| Item | Value |
|---|---|
| Snapshot commit | `8c39020` (tag `baseline-2026-11-01`, branch `archive/pre-overhaul-2026-11-01`) |
| Parent | `58180d2` on `LangChain-v1.0` (last commit before the uncommitted refactor) |
| FYP submission version | `1274d09` (tag `fyp1-submission`; same commit as `main` and `LangChain-v0.x`) |
| Overhaul branch | `overhaul/2026-11` |
| Known state | Backend does not start (see C1). Snapshot preserved as-is on purpose. |

## Environment

| Item | Value |
|---|---|
| OS | Windows, Git 2.48.1 |
| Python | 3.11.9 (project venv at `.venv`, not committed) |
| Global packages | `pip-freeze-global.txt` (historical record only; not used for installs) |
| Project dependencies | `requirements-baseline.txt` (direct dependencies, pinned to installed versions) |

The root `requirements.txt` is a full freeze of an older environment and does
not match what actually runs (for example it pins langgraph 1.0.7 while 1.2.10
is installed, and it omits `aiosqlite`). It is kept unchanged for now and will
be replaced during the overhaul.

## Reproducing the baseline findings

```bat
.venv\Scripts\python -m pip install -r docs\baseline\requirements-baseline.txt
set LANGCHAIN_TRACING_V2=false
set LANGSMITH_TRACING=false
set PYTHONDONTWRITEBYTECODE=1
.venv\Scripts\python reproduce_findings.py > docs\baseline\reproduce-2026-11-01.txt 2>&1
```

Tracing is disabled so that no trace is uploaded to LangSmith during baseline runs.

## Known issues at baseline

Evidence levels: **runtime** = reproduced by executing code; **code** = confirmed by reading the exact source lines.

| ID | Issue | Evidence |
|---|---|---|
| C1 | Backend fails to import (`medical_knowledge_base`, `profile_updates_ctx`, `NextStepRequest` no longer exist where they are imported from) | runtime |
| C2 | `graph.py` reads and writes `status`, `error_message`, `budget_summary`, which `AgentState` does not declare | runtime |
| C3 | LangGraph silently drops state keys that are not in the schema | runtime |
| C4 | Input guard is bypassed: a blocked request ("buy kidney") still reaches medical planning because `status` is dropped. Fixing C2 alone would expose a KeyError (`finalize` missing from the route map). C2 and C4 must be fixed together | runtime (on the real graph) |
| C5 | `UserProfile(**frontend_profile)` drops trip fields (`current_trip=None`) | runtime |
| C6 | Budget circuit breaker reads `estimated_budget_usd`; the model field is `estimated_budget`, so the budget is always 0 | runtime |
| C7 | Plan page sends only `{sessionId}`; the hook reads `profileData`, so the backend receives an empty profile | code |
| C8 | No token verification anywhere in the backend (`main.py` is the only FastAPI app); frontend falls back to `default-session` | code |
| C9 | Postgres initialisation failure silently falls back to in-process `MemorySaver` | code |
| C10 | Travel prompt reads `current_trip.companions` (does not exist; the field is `num_guests`); budget tool ignores party size | code |
| C11 | Verifier passes when data is missing (prompt) and on exceptions (`travel_subgraph.py`) | code |
| C12 | Checkpoint deserialises unregistered Pydantic types; LangGraph warns this will be blocked in a future version | runtime |

Other baseline facts:
- `.env` enables LangSmith tracing by default (`LANGCHAIN_TRACING_V2=true`).
- The logger resolves its root with `from_root`, which walks up from the installed package location. On the developer machine this resolved to the user home directory, which is itself a git repository, so logs were written outside the project. A project-local `.venv` avoids this until the logger is fixed.
- Unit tests at baseline (`.venv`, Python 3.11.9): 193 passed, 4 failed, all four in `test_policies.py` (tests out of sync with the policy implementation). See `pytest-2026-11-01.txt`.
- Reproduction script in `.venv` with tracing disabled: 12 of 12 findings confirmed, no LangSmith calls, logs written to the project `log/` folder. See `reproduce-2026-11-01.txt`.

## Roadmap

The single source of truth for the overhaul is `gocare-master-summary-and-roadmap.md`
(kept in the project knowledge base). The one-month plan:

1. Week 1: make it runnable (C1 to C10, C12; CI)
2. Week 2: business logic (medical-timeline anchor, deterministic ranking, policy gates, HITL with `interrupt()`)
3. Week 3: data provenance and evaluation
4. Week 4: security minimum, README and licence attribution
