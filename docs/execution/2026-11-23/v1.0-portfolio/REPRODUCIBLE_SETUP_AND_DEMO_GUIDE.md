# Reproducible setup and demo guide — GoWell MY v1.0

2026-11-23, Windows 11, branch `overhaul/2026-11`, HEAD `045948d` plus uncommitted work. GoWell MY was previously GoCare; internal identifiers (`GOCARE_*`, `ai_service`, package names) keep the old name on purpose.

Executor-prepared; not independently reviewed.

## 1. Interpreters (verified 23 Nov)

| Use | Interpreter | Why |
|---|---|---|
| Backend, backend tests, evaluation runners | `.venv\Scripts\python.exe` (3.11.9) | `firebase-admin` 7.4.0 is installed only here |
| Playwright B3 (on hold) | `%LOCALAPPDATA%\Programs\Python\Python311\python.exe` | Playwright 1.55.0 + Chromium 1187 only here |
| Frontend | Node 22.14.0, Next 15.5.29 | `frontend/node_modules` present |

Bare `python` may resolve to either; always use the full path.

## 2. Offline checks (no network, no keys, no database)

Free RAM must be at least 3 GB before each batch (AUTH-OD-24).

```bash
# Backend suite under OEB-1 (6 file batches, RAM-gated). Runner and network guard:
#   E:/Utar/Degree/Y3/FYP/FYP 2/v1.0-evidence-20261123/runner/{run.py,plugin/oeb_guard.py}
.venv/Scripts/python.exe -B "<evidence>/runner/run.py" <label> 6

# Frontend unit/contract tests and type check (from frontend/)
node --import ./test/support/register.mjs --test "test/*.test.mjs"
npx tsc --noEmit -p tsconfig.json

# Contract schema in sync (repository root)
.venv/Scripts/python.exe scripts/gen_frontend_types.py --check
```

## 3. Evaluations (offline, deterministic)

```bash
# RAG method evaluation v2 (synthetic corpus)
# PYTHONPATH=. is required: the runner imports ai_service and does not set sys.path itself
PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= PYTHONPATH=. .venv/Scripts/python.exe -B \
  ai_service/evaluation/rag_method_v2/run_rag_method_eval_v2.py --out <new file>

# Agent evaluation v2 (binds existing tests; two pytest processes: collection, then one run).
# Approximation of the authoritative run's environment, NOT an exact reproduction (queue.py; <runner> = E:/Utar/Degree/Y3/FYP/FYP 2/v1.0-evidence-20261123/runner):
PYTHON_DOTENV_DISABLED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 POSTGRES_URI= \
GOOGLE_API_KEY=dummy GOCARE_ENV=dev GOCARE_RUN_REPORTS=0 \
LANGCHAIN_TRACING_V2=false LANGSMITH_TRACING=false LANGSMITH_TRACING_V2=false \
PYTHONPATH="<runner>/plugin;$(pwd -W)" PYTEST_ADDOPTS="-p oeb_guard" OEB_RECORD=<new record file> \
  .venv/Scripts/python.exe -B ai_service/evaluation/agent_eval/run_agent_eval_v2.py --out <new file>
# queue.py additionally started from an allow-listed environment (all other variables removed, minimal PATH) and applied the RAM gate; this command does neither.

# Historical reproductions (unchanged): RAG v1.2 and Agent v1.1
.venv/Scripts/python.exe ai_service/evaluation/rag_v1_2/run_rag_eval_v1_2.py --db <copy of KB> --label <name>
.venv/Scripts/python.exe ai_service/evaluation/agent_eval/run_agent_eval_v1_1.py
```

Runners refuse to overwrite an existing `--out` file.

## 4. What the demo shows, and how each item is labelled

| Item | Label | Source |
|---|---|---|
| Medical options, flights, hotels, transport, services, diet (9 options) | **Synthetic demo data** (banner "DEMO MODE · synthetic data", names end "(synthetic)") | `ai_service/src/agentic/demo/scenario.py` |
| Unknown prices | shown as unknown, never 0 | E-2 budget rules |
| Recovery check | basis disclosed (treatment and return dates) | E-3 |
| Real context card (documentation only) | "Public-sector hospital beds by state, 31 Dec 2024. Source: Ministry of Health Malaysia via data.gov.my, CC BY 4.0. Aggregate capacity only; not a list of providers." | `ai_service/evaluation/data_provenance_v1/` |
| Doctors, real prices, accreditation, ratings, stock images | **not shown as genuine** | restricted (governance audit §1) |

GoWell MY does not diagnose, guarantee outcomes, book anything or have provider partnerships.

## 5. Running the demo backend (only when the owner runs it; B3 itself is on hold, OD-07)

Git Bash, repository root. `POSTGRES_URI=` must be empty **in Git Bash**: PowerShell 5.1 `$env:POSTGRES_URI=''` deletes the variable and `.env` would supply one.

```bash
PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= GOCARE_DEMO_MODE=1 GOCARE_ENV=dev \
GOCARE_FIREBASE_PROJECT_ID=<demo project id> PYTHONIOENCODING=utf-8 \
.venv/Scripts/python.exe -m uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
```

Continue only if the log shows `Using in-memory checkpointer` and neither `Using Postgres checkpointer` nor `Postgres unavailable`. Frontend: `cd frontend && npm run dev -- -H 127.0.0.1` (the stored `.next` build pre-dates the auth cutover; do not use `next start`).

## 6. Rollback

Backups verified 23 Nov (`v1.0-evidence-20261123/phase0/backup_verification.txt`). Work in this programme added new files only (see `CURRENT_STATE_AND_EVIDENCE_MANIFEST.md` §5); rollback = delete those files. Authentication rollback: backup `gowellmy-auth-B2-20261122-2245`, both halves together, owner-confirmed.
