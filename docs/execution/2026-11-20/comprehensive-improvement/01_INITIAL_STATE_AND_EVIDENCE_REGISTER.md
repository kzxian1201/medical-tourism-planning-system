# 01 Initial state and evidence register (2026-11-20, ~20:35 local)

## Initial state (verified at start of this execution)
| Item | Value | Method |
|---|---|---|
| Branch / HEAD | `overhaul/2026-11` / `045948d` | `git branch --show-current`, `git rev-parse` |
| Working tree | 0 staged, 61 modified, 160 untracked (151 + 9 engineering-validation docs) | `git diff --cached/--name-only`, `git ls-files --others` |
| Files changed after 20 Nov 16:00 (excluding the engineering-validation docs) | none | `find -newermt` |
| Processes | backend only, `127.0.0.1:8000` (PID 24100); no frontend server; nothing stopped or started | `netstat -ano` |
| Free memory | 2.83 GB (3.12 GB before the agent-evaluation run) | CIM |
| Backups | `backup/gowellmy-exec-20261120` 31-entry manifest, 0 mismatches vs workspace; 18 Nov `gowellmy-preserve-20261118-1358` OK | `cmp` loop (engineering-validation gate) |
| KB | active `0784932f…` (`ai_service/src/db/medical_knowledge.db`); staged `0acc8ef5…` (`kb-staging/deterministic-20261118/medical_knowledge.deterministic.db`) | `sha256sum` |
| Python deps (installed) | langchain 1.3.14, langchain-core 1.5.3, langgraph 1.2.10, langgraph-checkpoint 4.1.1, langgraph-checkpoint-postgres 3.0.4, langsmith 0.6.6 (required by langchain-core), langchain-google-genai 4.2.0, langchain-groq 1.1.1, fastapi 0.120.4, pydantic 2.12.4, psycopg 3.3.2 | `importlib.metadata` |
| Frontend deps (installed) | next 15.5.29, react 19.1.1, sharp 0.34.4 (via next only) | `npm ls` |

## Evidence register
Classes: IMPLEMENTED · TESTED · MEASURED · DOCUMENTED · PROPOSED · BLOCKED · NOT IMPLEMENTED. "Verified now" = re-checked in this execution.

| ID | Claim | Class | Source | Test / benchmark | Date | Method | Result | Limitations | Verified now |
|---|---|---|---|---|---|---|---|---|---|
| EV-01 | Fixed LangGraph workflow input_guard → medical → travel → logistics → finalize/close_early → output_guard | IMPLEMENTED | `graph.py:397-435` | `test_graph_flow.py` | 20 Nov | source read | as stated | — | yes |
| EV-02 | Static HITL pauses before travel, logistics, finalize | IMPLEMENTED, TESTED | `graph.py:446-448` | `test_r3_hitl_input.py`, agent eval AE-13/15 | 20 Nov | agent-eval run | PASS | static pattern, not `interrupt()` | yes |
| EV-03 | Free text while paused never resumes (R3) | TESTED | `main.py:315-531` | AE-13 (9 cases) | 20 Nov | agent-eval run | PASS | scripted agents | yes |
| EV-04 | Recovery cannot PASS without treatment_date + required_recovery_days | TESTED | S6-B1 | AE-11 (28 cases) | 20 Nov | agent-eval run | PASS | — | yes |
| EV-05 | Finalize requires accepted PASS for the chosen pair | TESTED | P0-1 | AE-19 (7 cases) | 20 Nov | agent-eval run | PASS | — | yes |
| EV-06 | Retry ≤ 3 attempts, terminal errors not retried | TESTED | `graph/retry_budget.py` | AE-08/09 | 20 Nov | agent-eval run | PASS | fake providers | yes |
| EV-07 | Restart resume on PostgreSQL | TESTED (18 Nov) / BLOCKED now | DB-01 | AE-14 | 20 Nov | skipped (no throwaway DB URI) | NOT_EXECUTED | 18 Nov result not re-run | partly |
| EV-08 | RAG retrieval metrics v1.1 | MEASURED | `evaluation/rag_v1_1` | 2 runs | 20 Nov | deterministic runner | see `rag/` | curated 33-record corpus; developer labels | yes |
| EV-09 | v1 "precision@3 0.987" | DOCUMENTED (mislabelled) | v1 results | — | 20 Nov | recomputation | superseded (ER-1) | — | yes |
| EV-10 | Architecture comparison A-D | MEASURED (stand-ins) | `agent_arch/harness.py` | 8 tests | 20 Nov | stored result + source review | see `architecture/` | no model; D safe by construction | yes |
| EV-11 | Real latency / tokens / cost | NOT IMPLEMENTED (no data) | run reports | — | — | 17 scripted reports: 0 model calls | — | needs live run | yes |
| EV-12 | Backend verifies identity | NOT IMPLEMENTED | `main.py:635` | — | 20 Nov | grep (0 hits for token verification) | client `user_id` trusted | — | yes |
| EV-13 | Per-session concurrency control | NOT IMPLEMENTED | `main.py` (no lock) | AE-16 partial | 20 Nov | grep + run | sequential duplicate rejected; concurrent untested | — | yes |
| EV-14 | LangSmith tracing | NOT IMPLEMENTED (forced off by default) | `env.py:34-37` | — | 20 Nov | source read | SDK present, tracing off unless `GOCARE_TRACING` | `.env` not read (policy) | yes |
| EV-15 | DATA-02 | BLOCKED (GATED) | `DATA02_ACTIVATION_READINESS_ASSESSMENT.md` | — | 20 Nov | hashes | active ≠ staged | — | yes |
| EV-16 | Plan history persistence | NOT IMPLEMENTED | `SessionContext.tsx:277` `handleAgentResponse` has no caller | — | 20 Nov | grep | plans not saved | — | yes |
| EV-17 | Next.js 15.5.29 | IMPLEMENTED | lockfile, node_modules | build/tests 20 Nov (earlier report) | 20 Nov | `npm ls` | as stated | build not re-run now | partly |
| EV-18 | sharp 0.34.4 advisories | DOCUMENTED | `npm ls` | — | 20 Nov | dependency path | exposure low, non-zero | exploitability untested | yes |
