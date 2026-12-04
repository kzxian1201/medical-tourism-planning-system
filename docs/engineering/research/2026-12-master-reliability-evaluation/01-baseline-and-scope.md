# 01 — Baseline and scope

The baseline manifest is `docs/engineering/research/2026-12-03-master-sprint-baseline.md`. It records the repository state, the components reused, the gaps, the risks and the files expected to change.

## Scope executed

| § | Work package | Outcome |
|---|---|---|
| 2 | Planner multi-model: registry, roles, runtime fallback, streaming safety, selection policy | Implemented and tested offline (doc 02, doc 03) |
| 3 | LangSmith security, tracing gate, pricing registry, observability tests | Implemented and tested offline (doc 04) |
| 4 | RAG method comparison | Run offline (doc 05) |
| 5 | Agent-level evaluation | Run offline (doc 06) |
| 6 | Independent LLM evaluation | Offline judge validation; live mode prepared and refused without authorisation (doc 07) |
| 7 | Whole-system evaluation | Run offline (doc 08) |
| 8 | Performance, token and cost measurement | Measured with mock execution; live rows NOT_AVAILABLE (doc 09) |
| 9 | Regression: backend, frontend, build, contract | Run (doc 10) |

## Not in scope, and not done

- Live model or API calls, Firebase, deployment, commits or pushes: not authorised (doc 12 §H).
- README: unchanged.
- Frontend: no source changes.
- No new runtime dependency. The only dependency change is the langsmith patch-level security pin.

## Execution-mode vocabulary used in every document

| Label | Meaning |
|---|---|
| IMPLEMENTED | Code exists in the working tree |
| TESTED OFFLINE | Exercised by deterministic tests with fake or scripted models; network blocked |
| VERIFIED WITH LIVE PROVIDER | Observed against a real provider. **Nothing in this sprint has this label** |
| VERIFIED END-TO-END | Real browser + real backend + real models + real Firebase. **Nothing in this sprint has this label** |
| NOT VERIFIED | No evidence |
| BLOCKED PENDING AUTHORIZATION | Prepared; needs the owner's authorisation |
