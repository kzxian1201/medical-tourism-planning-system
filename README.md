# GoWell MY — medical-trip planning assistant (final-year project)

GoWell MY helps an international patient plan a medical trip to Malaysia: treatment and hospital options,
then flights and a hotel, then local logistics, with a budget summary and an explicit approval by the
user at every step. It **suggests only**: it does not book, pay, diagnose or give medical clearance.
The repository and code still use the earlier internal name **GoCare**.

**Status (25 Nov 2026): a working offline prototype preparing for a concept demo on 30 Nov 2026. It is
not production-ready.** It runs as one process with in-memory sessions and checkpoints: plans and paused
sessions do not survive a restart, and multiple workers are not supported. The open gaps (durable
finished-plan storage, backend account-data deletion, live-model evaluation, log redaction and others)
are listed in [`docs/gap-register.md`](docs/gap-register.md).

## Architecture in one paragraph
A Next.js (pages router, React, TypeScript) frontend with Firebase sign-in talks to a FastAPI backend
over one streaming endpoint (`POST /chat/stream`, Server-Sent Events). The backend runs a LangGraph
workflow whose order is fixed in code: input guard → medical → (pause) → travel → (pause) → logistics →
(pause) → finalize. Each department has one LLM planner with structured output and an allow-listed set of
tools; deterministic code decides budget totals, recovery dates, knowledge-base provenance, which choices
are valid, and whether a plan may be finalized. Before any model call, a deterministic intent check refuses
banned requests and asks again when the message and profile name no treatment. Every medical option is
gated against the budget (20% tolerance; other or unstated currencies are never compared or converted).
The recovery check passes only with a reviewed recovery-evidence record for the selected treatment
(`ai_service/src/data/recovery_evidence.json`, currently empty, so live recovery checks are incomplete);
the planner's own estimate is never used. Each run writes a metadata-only report with timings, tokens and a
decision trace (`log/runs/`). It is a code-orchestrated workflow with LLM steps inside
it, not an autonomous multi-agent system, and its knowledge base is a small SQLite keyword lookup, not
retrieval-augmented generation. Details: [`docs/architecture/architecture-overview.md`](docs/architecture/architecture-overview.md)
and [`docs/technical-overview.md`](docs/technical-overview.md).

## What the evidence covers
| Evidence | Where |
|---|---|
| Offline unit and graph tests (fake or scripted agents) | `ai_service/test/agentic` (backend), `frontend/test` (frontend) |
| PostgreSQL checkpoint persistence and restart | opt-in tests run on a disposable local database on 18 Nov 2026 (not a supported deployment: sessions are memory-only) |
| Browser journey up to the logistics pause | `e2e/test_b3_demo_journey.py` (owner-reported run) |
| Firestore ownership rules | emulator tests; cloud deployment owner-reported |
| Knowledge-base lookup quality | 30-case developer-written dataset, `ai_service/evaluation/` |
| End-to-end API journey and failure scenarios (demo mode, network blocked) | `ai_service/test/agentic/test_ws_f_e2e_acceptance.py` |
| Live model quality, latency, cost | **none yet** (no live run has been made) |

The evaluation registry ([`docs/evaluation/evaluation-registry-v1.md`](docs/evaluation/evaluation-registry-v1.md))
keeps these execution modes separate. Acceptance decisions are in
[`docs/progress/acceptance-register.md`](docs/progress/acceptance-register.md).

## Running it locally
Requirements: Python 3.11, Node.js 22 (as in CI).

Backend (from the repository root):
```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt     # Windows; use .venv/bin/python elsewhere
.venv/Scripts/python -m uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
```
Configuration is read from environment variables or a local `.env` (never commit it). Live mode needs
model and tool keys (`GOOGLE_API_KEY`, `GROQ_API_KEY`, `SERPER_API_KEY`, `RAPID_API_KEY`). Checkpoints and
sessions are in memory; `POSTGRES_URI` exists for the opt-in checkpoint tests only and does not make
sessions durable.
`GOCARE_DEMO_MODE=on` replaces every model call with scripted agents and a synthetic scenario (no keys
needed; refused in production).

Frontend (`frontend/`):
```
npm ci
npm run dev          # http://localhost:3000
```
It needs `NEXT_PUBLIC_BACKEND_BASE_URL` and the `NEXT_PUBLIC_FIREBASE_*` web-app settings in
`frontend/.env.local` (not committed).

## Tests
```
GOCARE_RUN_REPORTS=0 .venv/Scripts/python -m pytest -q                       # backend, offline
cd frontend && node --import ./test/support/register.mjs --test "test/*.test.mjs"
cd frontend && npx tsc --noEmit -p .
```
PostgreSQL tests run only with `GOCARE_TEST_POSTGRES_URI` set to a throwaway database; ordinary test runs
are isolated from any developer database.

## Known limitations (summary)
Sessions are owned by the signed-in user and run one at a time, but they are kept in memory only (lost
on restart; single process). The finished plan is kept only in the browser tab: it is not saved to
Firestore or to the account. Deleting an account does not delete backend planning data. No recovery
evidence has been reviewed yet, so outside demo mode the recovery check is always incomplete. The flight
search is one-way, so the budget estimate is never complete and "within budget" is never confirmed. The
active knowledge base was rewritten by an LLM step (a deterministic seed-faithful rebuild is staged, not
activated); retrieval is a keyword lookup with no reranking. There is no live-model evaluation; browser
tests stop at the logistics pause; logs are not redacted. See the gap register.
