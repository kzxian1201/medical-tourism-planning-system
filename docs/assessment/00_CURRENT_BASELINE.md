# 00 — Current Baseline and Source Index

**Assessment date:** 2026-11-28 (Asia/Kuala_Lumpur, UTC+8)
**Assessor:** Claude Code (AI assistant), working in the owner's local repository
**Mode:** local, offline. No `.env` or `frontend/.env.local` was opened. No Firebase, Firestore, live model, external API, database mutation, deployment, `git add`, `commit`, `push`, `reset`, `clean` or `stash` was used.

---

## 1. Repository baseline (captured before any change)

| Item | Value |
|---|---|
| Repository root | `E:/Utar/Degree/Y3/FYP/FYP 2/test/medical-tourism-planning-system` |
| Branch | `overhaul/2026-11` (tracks `origin/overhaul/2026-11`, **ahead 11**, not pushed) |
| HEAD | `9adb8605d938a0ffee6dbc85e469fb7fbe9dc7fe` — `chore: consolidate GoWell MY repository architecture` (2026-11-26) |
| Staged changes | none |
| Working tree (`git status --porcelain`) | 57 entries: **33 modified**, **24 untracked** (directory-collapsed); 41 untracked files when expanded (`-uall`) |
| Snapshot of the initial status | kept for comparison in the session scratchpad; reproduced in `10_GIT_CLOSURE_PREPARATION.md` §1 |

### 1.1 Who owns the working-tree changes

None of the 57 entries were made by this task. They are:

| Group | Entries | Origin (evidence) |
|---|---|---|
| Phase 3 (W0–W3), Phase 4, Phase 4.1 and Phase 5 UI work | 30 modified frontend files, 20 new frontend files (UI primitives, `workspace/`, motion, fonts, 2 tests) | `v1.0-evidence-20261123/phase3-…`, `phase4-…`, `phase4.1-…`, `phase5-final-experience-20261128/IMPLEMENTATION_REPORT.md` §2 |
| Phase 5 backend copy-only change (4 strings) | `ai_service/main.py`, `ai_service/src/agentic/graph/subgraphs/medical_subgraph.py`, `ai_service/src/agentic/policies/budget_gate.py` | Phase 5 report §11.1 |
| Owner-placed source material | `docs/reference/<original FYP report>.pdf` (owner-held, filename withheld: it contains personal student information) (9.4 MB), `docs/reference/original-fyp` (an **empty file**, 0 bytes) | placed by the owner for this task |
| Owner root artefacts (left untracked by owner decision D-2) | `1`, `c`, `Claude outputs/`, `.claude/skills/*`, `GoWell MY UIUX.pdf`, `current uiux.odp` | `final-repository-git-closure-20261126` |

### 1.2 Ignored files relevant to operation (names only)

`.env` (secrets; **not opened**), `frontend/.env.local` (not opened), `.venv/`, `.langgraph_api/`, `.pytest_cache/`, `__pycache__/` trees, `log/` (run reports), `frontend/node_modules/`, `frontend/.next/`, one ignored pytest log under `ai_service/evaluation/agent_eval/results/`.

### 1.3 Versions and runtime configuration (names only, from source code)

| Item | Value |
|---|---|
| Backend | FastAPI app `GoWell MY API` version `3.0.0` (`ai_service/main.py`), Python 3.11 `.venv` |
| Frontend | `frontend` 0.1.0, Next.js ^15.5 (pages router), React 19, TypeScript ^6, Tailwind 3.4, Firebase JS SDK ^12.3 |
| Workflow engine | LangGraph with an in-memory checkpointer by default (Postgres only if `POSTGRES_URI` is set and reachable) |
| Backend variables read by code | `GOCARE_ENV`/`ENV`, `GOCARE_DEMO_MODE`, `GOCARE_FIREBASE_PROJECT_ID`, `EXTERNAL_TOOLS`, `EXTERNAL_TOOLS_ALLOW`, `POSTGRES_URI`, `CORS_ORIGINS`, `GOCARE_RUN_REPORTS`, `GOCARE_LOG_LEVEL`, `GOCARE_TRACING`, `LANGSMITH_TRACING`, `PLANNER_MODEL`, `VERIFIER_MODEL`, `CURATOR_MODEL`, `AUDITOR_MODEL`, `*_MAX_OUTPUT_TOKENS`, `MODEL_MAX_RETRIES`, `MODEL_REQUEST_TIMEOUT`, `ENABLE_MODEL_SUMMARIZATION`, `PROMPT_VERSION`, `GOWELL_MODEL_CALL_CAP`, `GOWELL_MAX_COST`, `GOWELL_PRICING_JSON`, `GOWELL_PIN_MODELS`, `GOWELL_RECOVERY_EVIDENCE_PATH`, `GOWELL_ISOLATED_TEST_ENV`, `GOWELL_TESTING_CREDENTIAL_MODE`, provider keys named in README (`GOOGLE_API_KEY`, `GROQ_API_KEY`, `SERPER_API_KEY`, `RAPID_API_KEY`) |
| Frontend variables | `NEXT_PUBLIC_BACKEND_BASE_URL`, `NEXT_PUBLIC_FIREBASE_{API_KEY,APP_ID,AUTH_DOMAIN,MEASUREMENT_ID,MESSAGING_SENDER_ID,PROJECT_ID,STORAGE_BUCKET}` |

### 1.4 Test commands, runners and demo capability (as documented in the repository)

| Purpose | Command (source) |
|---|---|
| Backend CI suite | `.venv/Scripts/python.exe -m pytest ai_service/test/agentic -q` (`.github/workflows/ci.yml:38`) |
| Contract schema current | `python scripts/gen_frontend_types.py --check` (`ci.yml:35`) |
| Frontend unit suite | `cd frontend && node --import ./test/support/register.mjs --test "test/*.test.mjs"` (`ci.yml:60`) |
| Generated TS types match schema | `npm run gen:types` + `git diff --exit-code -- types/generated` (`ci.yml:54`) |
| Type check (reported, not enforced) | `cp jsconfig.json tsconfig.json; npx tsc --noEmit --jsx preserve` (`ci.yml:66`) — in CI it overwrites `tsconfig.json`; locally run against a copy |
| Lint / build | `npm run lint`, `npm run build` (`frontend/package.json`) |
| Browser E2E (B3) | `e2e/test_b3_demo_journey.py` — **requires real Firebase sign-in; never run in this repository by an AI session** |
| RAG method (record-level, synthetic) | `python -m ai_service.evaluation.rag_method_v2.run_rag_method_eval_v2 --out <new path>` |
| RAG metrics (KB lookup) | `ai_service/evaluation/rag_v1_2/run_rag_eval_v1_2.py --db <db> --out <new path>` |
| Agent offline evaluation | `ai_service/test/agentic/test_live_bounded_v1_harness.py` (DRY L01–L10), `agent_eval/run_agent_eval_v2_0_1.py --out <new path>` |
| Demo mode | `GOCARE_DEMO_MODE=on` (scripted agents + synthetic scenario `gocare-demo-jakarta-kl-knee-v1`; refused in production) |
| Demo replay capture | `GOWELL_DEMO_REPLAY_OUT=<dir> pytest ai_service/test/agentic/test_ws_f_demo_replay_capture.py` + `frontend/scripts/build_demo_replay.mjs` |
| Browser automation available locally | Global Python 3.11 has Playwright 1.55 with Chromium and its ffmpeg build (WebM video). The project `.venv` has no Playwright. No system `ffmpeg` (no MP4 encoder). |

### 1.5 Are the Phase 3–5 changes actually present?

Yes. Spot checks against the Phase 5 report §2: `frontend/motion/useReveal.ts`, `frontend/lib/listedTime.ts`, `frontend/test/p5_listed_time.test.mjs`, `frontend/components/workspace/ConciergePanel.tsx` exist; the four backend strings now say "start a new plan" (`budget_gate.py:116` `currency_mismatch_message`). Test counts were re-measured in `02_OFFLINE_REGRESSION_RESULTS.md` rather than copied.

---

## 2. Historical test counts — do not add them together

| Figure | What it actually is | Version / scope | Status today |
|---|---|---|---|
| 2,903 passed / 16 skipped | Backend `pytest ai_service/test/agentic` | HEAD `9adb8605` + Phase 3–5 tree (Phase 5 report) | Re-measured in `02` |
| 2,245 | Backend run of record of 2026-11-23 (~10:45): 2,228 passed, **2 failed** (known boundary failures), 15 skipped; `v1.0-evidence-20261123/runner/out/post/b*.xml`. Different code version (before the 25–26 Nov work). | historical | Superseded; not reused |
| 340 | Frontend unit tests (`node --test`) after Phase 5 (337 + 3) | Phase 5 tree | Re-measured in `02` |
| 253 browser checks | Phase 5 Playwright checks against a **stub harness** (`/zz-validation-harness`, synthetic fixtures, no backend, no Firebase). Not E2E. | Phase 5 evidence folder | Not re-run (harness lives outside the repo); cited only as UI evidence |

These are different suites, versions and execution modes. No total is quoted anywhere in this assessment.

---

## 3. Source index

Authority levels: **A** = current source code and tests (sole truth for implementation); **B** = latest owner-decision record; **C** = latest evidence package for its topic; **D** = historical record (context only).

| # | Path | Purpose | Date | Authority | Current / historical | Conflicts |
|---|---|---|---|---|---|---|
| S01 | `ai_service/`, `frontend/`, `e2e/` source and tests | Implementation | 2026-11-28 tree | A | current | — |
| S02 | `docs/reference/<original FYP report>.pdf` (owner-held, filename withheld: it contains personal student information) (281 pp.) | Original FYP report: problems, objectives, scope, architecture, tests, limitations | 2025 (file dated 2025-10-13) | D (baseline) | historical baseline | Describes a single Planning Agent calling three main tools, Gemini, Serper, Amadeus, SQLite RAG. Current code differs (see `01`). |
| S03 | `docs/reference/original-fyp` | Expected original-FYP folder | — | — | **empty file (0 bytes)** | Nothing to read; reported, not invented |
| S04 | `README.md` | Product status summary | 2026-11-25 | C | current but dated | States "international patient" as the user; this assessment uses domestic + international (owner brief, 2026-11-28). Says "Tests" root `pytest -q` (CI uses `ai_service/test/agentic`). |
| S05 | `docs/technical-overview.md`, `docs/architecture/architecture-overview.md`, `docs/adr/ADR-001-agentic-workflow.md` | Architecture | ≤ 2026-11-18 | C/D | partly dated | Verified against code in `01` |
| S06 | `docs/gap-register.md` | Gap register | 2026-11-21 | D | superseded by S10 `07_…GAP_REGISTER.csv` and by `09` here | — |
| S07 | `docs/progress/acceptance-register.md` and per-milestone records | Acceptance history | 2026-11-02 → 18 | D | historical | — |
| S08 | `docs/evaluation/evaluation-registry-v1.md`, `ai_service/evaluation/registry_v1.json` | Evaluation registry | 2026-11-2x | C | current | — |
| S09 | `v1.0-evidence-20261123/final-internal-execution-closure-20261126/` (`00`–`14`) | Last engineering execution closure: gates, Agent DRY pass, RAG E1/E2 status | 2026-11-26 | C | current for evaluation gates | — |
| S10 | `v1.0-evidence-20261123/pre-uiux-production-readiness-closure-20261126/` (`07` gap CSV, `09` demo scope, `10` claim matrix) | Readiness, frozen demo claim set | 2026-11-26 | B/C | current (frozen claim set, condition C-2) | Memory note says international users primary, domestic secondary; owner brief of 2026-11-28 says both primary → this assessment follows the newer brief |
| S11 | `v1.0-evidence-20261123/final-repository-git-closure-20261126/` | Commit `9adb8605` record; owner preference: **no AI co-author trailer** | 2026-11-26 | B | current | Conflicts with the generic tool attribution default; the owner's explicit preference wins (`10`) |
| S12 | `v1.0-evidence-20261123/phase3-…`, `phase4-…`, `phase4.1-…`, `phase5-final-experience-20261128/` | UI/UX implementation reports, UX writing guide, screenshots | 2026-11-27 → 28 | C | current for UI | Phase 5 browser checks are harness-only |
| S13 | `v1.0-evidence-20261123/phase2-full-product-experience-upgrade-20261127/` | Design-system / redesign package, OD-P2-01..19 | 2026-11-27 | C | current design direction | OD-P2-02 (B3-locked copy) still open |
| S14 | `v1.0-evidence-20261123/demo-replay-20261125/` | Offline replay site of real demo-mode backend runs | 2026-11-25 | C | current method, older capture | Rebuilt from current source in `artifacts/demo/` |
| S15 | `v1.0-evidence-20261123/r2.5-…`, `r2.6-…` owner decision records | Owner decisions A1–A8, K-1, U-1..U-10 | 2026-11-26 | B | current | — |
| S16 | `v1.0-evidence-20261123/portfolio-drafts/` | Portfolio outline and presentation script drafts | 2026-11 | D | drafts | Not used as evidence |
| S17 | `e2e/test_b3_demo_journey.py` and `docs/progress/b3-playwright-browser-e2e.md` | Real-browser E2E (owner-run only) | frozen | C | current test, **not run since** | README calls it "owner-reported run"; later closures record B3 as **not run / BLOCKED**. Treated as NOT RUN. |

### 3.1 Recorded conflicts and how they were resolved

| Conflict | Sources | Resolution |
|---|---|---|
| Primary user group | S10 memory/closure ("international primary, domestic secondary") vs owner brief 2026-11-28 ("both primary") | Newer owner brief applies. The current profile only accepts a **USD** budget and the backend never converts currency, so a domestic MYR budget is not supported → gap `G-P1-03` in `09`. |
| B3 browser E2E status | S04 README ("owner-reported run") vs S09/S10 (B3 not run, BLOCKED) | Conservative: **NOT RUN** for the current tree. |
| Test entry point | S04 README `pytest -q` (repository root) vs CI `pytest ai_service/test/agentic` | CI command used; root collection also includes unmaintained `legacy_v0`. |
| Commit attribution | Tool default (co-author trailer) vs owner preference 2026-11-26 (no AI trailer) | Owner preference; recorded in `10`. |
