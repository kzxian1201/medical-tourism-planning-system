# Owner decisions required

| # | Decision | Options | Recommendation | Unblocks |
|---|---|---|---|---|
| OD-A | Use RAG v1.1 figures in portfolio material and amend the 20 Nov wording via a doc-sync batch | approve / defer | approve (P0 evidence integrity) | correct portfolio claims |
| OD-B | Review labels: RAG v1.1 cases (`manual_review_status: pending`) and agent scenarios, including AE-02's expected behaviour for ambiguous intent | review / defer | review before 30 Nov | RAG v2, AE-02 |
| OD-C | sharp | `images.unoptimized: true` / sharp ≥ 0.35.5 override / accept for localhost demo | `images.unoptimized: true` | PR-10 |
| OD-D | Apply GAP-KB-1 amendment + E-2 v2 to the repo, then the main-repo full suite, then DATA-02 activation | approve / defer | approve the apply-and-test step; activation as a separate decision | DATA-02 G4-G7 |
| OD-E | Per-session lock + idempotency (`security/SESSION_CONCURRENCY_DESIGN.md`) | approve / defer | approve (small, tested design) | AE-16 full, PR-3 |
| OD-F | UI P1 fixes U-1..U-5, U-8 | approve all / subset | approve U-1, U-2, U-8 first | demo reliability, a11y |
| OD-G | E-1 live smoke (credentials, cost cap) | approve / defer | approve one capped run | performance baseline, live coverage |
| OD-H | SEC-01 implementation | before / after 30 Nov | after the demo unless the demo leaves localhost | AE-17, PR-1/2, 1C F8 |
| OD-I | `PlanEvaluator` dormant LangSmith feedback path | guard / remove / keep | guard behind `GOCARE_TRACING` | PR-12 |
| OD-J | langgraph ≥ 1.2.14 in a scratch clone | approve / defer | approve test-only first | advisory |
| OD-K | Wave-0 1C revision (F1-F5) and retention (F9) | approve / defer | defer until SEC-01 keying is decided | PR-6 |
| OD-L | R8 dynamic interrupts, LangSmith, Deep Agents, UI UX Pro Max | defer | defer | — |
| OD-M | Quantity for `per knee` costs on bilateral requests | define rule / leave unsupported | leave unsupported (no inference) until a rule is specified | — |
