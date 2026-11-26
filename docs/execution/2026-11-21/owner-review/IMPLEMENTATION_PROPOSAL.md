# Implementation proposal (NOT executed; needs separate explicit owner approval)

Every step keeps history: new versions and new result files, with v1 / v1.1 / v1 scenario files and results unchanged.

| Order | Work | Touches | Depends on | Acceptance criteria | Priority |
|---|---|---|---|---|---|
| 1 | Errata ER-9..ER-11 appended to `00_ERRATA_AND_SUPERSESSION.md` (or a new errata file) | docs only | RD-7 | each erratum names the superseded figure and its evidence | P0 (portfolio integrity) |
| 2 | RAG runner v1.2: duplicates excluded from evidence metrics; unit "case-record pairs"; unique-record coverage; `unit_match` over observed ranges only; active cost reported as conformance | new `rag_v1_2/` runner + tests; v1.1 untouched | RD-1..RD-3 | hand-computed tests: active coverage 15/26 excl. duplicate; staged unit_match "n/a (0 observed)" under repo code; v1.1 numbers reproduced where definitions are unchanged | P1 |
| 3 | Dataset v1.2: difficulty annotations (RD-6), R-Q03 and KB-20 per owner decision, `manual_review_status` set by the owner | new dataset file | RD-4..RD-6 | v1.1 file unchanged; builder refuses to overwrite | P1 |
| 4 | Agent scenarios v1.1: AE-05a/b split; AE-19 field + TU1a/TU1b binding; AE-02 behaviour; AE-17 KNOWN_FAIL status in the runner | new scenario file; runner change for the KNOWN_FAIL verdict | RD-8..RD-11 | schema test passes; KNOWN_FAIL can never count as PASS; the HG-CROSS-SESSION gate shows KNOWN_FAIL | P1 |
| 5 | Re-run both evaluations; new result files; update the results docs | results/docs | 2-4 | hashes recorded; reproducibility re-checked | P1 |
| 6 | Coverage additions: verifier allow-list, a graph-level unknown-treatment test, an optional expected-fail cross-user test | tests | RD-11, RD-12 | new tests pass (or xfail strictly for the known gap) | P2 |
| 7 | AE-14 re-run on a disposable PostgreSQL | test run only | RD-13, ≥ 2 GB free memory | 2 DB-01 tests pass | P2 |
| 8 | Per-session lock + concurrency test (AE-16 full) | production code | RD-14 / OD-E | `SESSION_CONCURRENCY_DESIGN.md` criteria | P1 (separate approval) |

Out of scope even after approval of 1-7: production behaviour, KB content, DATA-02, SEC-01, UI, dependencies.
