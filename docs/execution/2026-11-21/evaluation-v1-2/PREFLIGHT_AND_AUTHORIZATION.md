# Preflight and authorisation (RD-1 to RD-14 execution)

Executed 2026-11-20 22:30 local (folder dated 2026-11-21 as instructed).

| Check | Result |
|---|---|
| Branch / HEAD | `overhaul/2026-11` / `045948d` |
| Git before | 0 staged, 61 modified, 215 untracked |
| RAM | **1.05 GB** free at start, 0.57 GB at its lowest, 1.26 GB at the end. Below 2 GB throughout, so only targeted tooling tests and evaluation runs were executed, one at a time, with memory checked between them |
| Disk | 180 GB free on E: |
| Running services (untouched) | backend `127.0.0.1:8000` (PID 24100); Windows service `postgresql-x64-18` **Running**, listening on `0.0.0.0:5432` and `[::]:5432` (all interfaces: noted as an observation; not changed) |
| Owner-review files (6) | present, unchanged: `REVIEW_PREFLIGHT.md`, `RAG_METRIC_AND_LABEL_REVIEW.md`, `AGENT_SCENARIO_REVIEW.md`, `OWNER_REVIEW_DECISIONS.md`, `IMPLEMENTATION_PROPOSAL.md`, `EXECUTION_SUMMARY.md` |
| Inputs inspected | RAG v1.1 dataset `16f47027…`, runner, results; errata file; agent scenarios v1 `5239bc6b…`, runner, result |
| Output folder | `docs/execution/2026-11-21/evaluation-v1-2/` did not exist; created |

## Authorisation map applied
| Decision | Done in this execution |
|---|---|
| RD-1, RD-2, RD-3 | new runner `rag_v1_2/` + tests + new result files |
| RD-4 | deferred: R-Q03 label unchanged (test asserts it) |
| RD-5 | preserved: V11-KB-20 stays `clarify` (test asserts it) |
| RD-6 | dataset v1.2 with exactly the 10 annotation changes (test asserts nothing else differs) |
| RD-7 | ER-9..ER-11 appended; the existing 14 lines verified byte-identical |
| RD-8, RD-9, RD-10, RD-11 | scenario file v1.1 + runner v1.1 (extends v1 by import) + tests; no production code |
| RD-11 expected-fail test | **not added** (optional; would need the API test harness under low memory; the gap is evidenced from code) |
| RD-12 | DEFERRED: the Demo gate is not met (`DEMO_GATE_ASSESSMENT.md`) |
| RD-13 | not executed: conditions not met (`EXECUTION_SUMMARY.md`) |
| RD-14 | design only (`RD14_PER_SESSION_LOCK_DESIGN.md`) |
