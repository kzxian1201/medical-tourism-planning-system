# Known limitations and risk register — GoWell MY v1.0

2026-11-23. Consolidates open items; source records are referenced, not rewritten. Severity is for the **portfolio demo** context, not production. GoWell MY v1.0 is not production-ready and is not presented as such (OD-11).

## 1. Data and evidence

| ID | Severity | Limitation | Evidence | Mitigation in v1.0 | Owner decision |
|---|---|---|---|---|---|
| L-D1 | High | No permissioned provider-level real data; 0 verified records in the KB | Data governance audit §1 | Demo runs on labelled synthetic data; real data limited to one aggregate CC BY slice | ND-2, ND-4 |
| L-D2 | High | 7 named doctor records of unconfirmed provenance | OD-14 | Excluded from demo, RAG v2 and real-data use | ND-3 |
| L-D3 | High | 44 unsourced prices in seed data; old seeds ship in the profile bundle and `frontend/public` | 23 Nov audit | Not presented as real; cleanup held (OD-17) | ND-7 |
| L-D4 | Medium | Active KB is LLM-rewritten; DATA-02 rebuild staged, not activated | `data-02-deterministic-kb-rebuild.md` | Not activated (instruction) | existing |
| L-D5 | Medium | Real slice is aggregate, public sector only; the counts were not independently verified | Provenance manifest | Shown as context with attribution only | ND-4 |
| L-D6 | Medium | Airport cache lacks the `city` field the lookup reads (0/6,726 rows) | 23 Nov audit | Not used in demo mode | post-demo |
| L-D7 | Low | `frontend/public/*.json` and the profile bundle carry Oct 2025 / current seed data | 23 Nov audit | Not displayed as provider data | ND-7 |

## 2. Evaluation

| ID | Severity | Limitation | Evidence |
|---|---|---|---|
| L-E1 | High | RAG v2 corpus and labels are synthetic and single-author; results are an engineering comparison, not real-world retrieval quality | `RAG_METHOD_EVALUATION_REPORT.md` |
| L-E2 | High | No neural embedding or reranker evaluated (no local model; adding one is a new dependency) | same |
| L-E3 | High | Agent Evaluation is offline (L1/L2) only; live model quality, tokens, cost and latency NOT EXECUTED | `AGENT_EVALUATION_V2_REPORT.md` |
| L-E4 | Medium | Agent scenarios bind existing tests; a scenario is only as strong as its tests (AT-52 b has a known detection gap) | same |
| L-E5 | Medium | Same author for system, tests, datasets and reports; no independent review (AUTH-OD-18) | all reports |
| L-E6 | Medium | Intent routing and ambiguous intent (AE-02) cannot be evaluated: there is no intent stage | v1.1 AE-02, v2 |

## 3. System and security (local demo)

| ID | Severity | Limitation | Evidence |
|---|---|---|---|
| L-S1 | High | B3 browser E2E on hold: the frontend–backend join over HTTP after the auth cutover is untested | OD-07; NF-36 |
| L-S2 | High | Sessions, runs and checkpoints are in memory in one process; a restart loses plans | Auth completion report §6 |
| L-S3 | High | Startup contacts PostgreSQL and runs `saver.setup()` before refusing a durable store if `POSTGRES_URI` is set; launch must set it empty (Git Bash) and disable dotenv | B3 preflight 23 Nov |
| L-S4 | Medium | Token revocation not checked (≈1 h window) | AUTH-OD-03 |
| L-S5 | Medium | No limits on sessions, runs, body or text size; API docs pages public | AUTH-OD-16 |
| L-S6 | Medium | Account and session deletion not implemented; profile page still promises deletion | AUTH-OD-12/22 |
| L-S7 | Medium | Network isolation of tests is by configuration only (OEB-1), not proven | Test plan §2 |
| L-S8 | Medium | `run_server.py` crashes when stdout is piped (emoji on cp1252); use the uvicorn command | B3 preflight |
| L-S9 | Low | Policy layer (`policies/`) not wired into the runtime graph | AG-01 |
| L-S10 | Low | Two baseline tests fail by test boundary (dotenv disabled; PostgreSQL driver/URI) | Regression report |

## 4. Programme risks to 30 November

| ID | Risk | Likelihood | Impact | Response |
|---|---|---|---|---|
| R-1 | B3 stays on hold and the HTTP join is never exercised | Medium | High | Present offline SIT honestly; run B3 when the hold is lifted |
| R-2 | Free RAM below the 3 GB gate blocks test batches | High (observed during the 23 Nov test runs, stored batch/step-start readings: 3.10–3.47 GB at 10:24–10:53; 3.32–3.44 GB at 12:01–12:03) | Medium | Batches wait or are reported BLOCKED, never skipped silently |
| R-3 | Synthetic results quoted as real-world quality | Medium | High | Every table carries "synthetic" in its caption |
| R-4 | Uncommitted work (205+ status entries) lost | Low | High | Backups verified; no commit before the demo (D-6) |
