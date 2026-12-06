# Production gap register (2026-12-06)

**Status vocabulary:** IMPLEMENTED_VERIFIED / PARTIAL / BLOCKED_OWNER / BLOCKED_EXTERNAL / NOT_STARTED / ACCEPTED_LIMITATION.

**Overall:** GoWell MY is an **engineering demonstration with staged evaluation**. It is **not** production-ready and **not** a production deployment.

| ID | Area | Gap | Priority | Status | What closes it | Evidence |
|---|---|---|---|---|---|---|
| G-01 | Model qualification | 0 models `QUALIFIED_FOR_PRODUCTION`; hosted evaluation not authorised; the local 1B model is unregistered and plans poorly | P0 for production | BLOCKED_OWNER | owner-authorised hosted evaluation under `live_bounded_v1`, then qualification | `ollama_local_llm_evaluation.md` |
| G-02 | Knowledge base | 0 of 6,667 records LIVE_APPROVED (rights); KPJ and doctors withheld | P0 for production | BLOCKED_OWNER | rights approvals per source | governance tally |
| G-03 | Signed-in E2E | login, session, chat, restore and logout not exercised in a browser | P1 | BLOCKED_OWNER (credentials) | test account via env vars, non-production project confirmed | `authentication_e2e_report.md` |
| G-04 | Cross-user isolation (real identities) | only unit and emulator coverage | P1 | BLOCKED_OWNER (second identity) | second test identity | same |
| G-05 | Flights | no permitted flight provider (RapidAPI pricing not establishable) | P2 | BLOCKED_EXTERNAL | confirmed free tier or a paid plan approved within budget | `provider_evaluation_matrix.md` |
| G-06 | Airport data | no licence | P2 | BLOCKED_EXTERNAL | licensed dataset | same |
| G-07 | MOH Beds | portal terms unreadable; dataset unsuited to provider use | P3 | BLOCKED_OWNER (OD-DATA-01) | see checklist | `moh_beds_governance_review.md` |
| G-08 | Deployment | no hosting, container, secret manager or staging host | P0 for production | NOT_STARTED | deployment design and owner approval | `security_and_operational_review.md` §4 |
| G-09 | Multi-worker | per-process RunManager, CostGuard and rate limits | P1 for production | ACCEPTED_LIMITATION (single worker) | shared store | same |
| G-10 | Alerting / scheduled monitoring | workflows not on `main`, so never run; no alerting | P2 | BLOCKED_OWNER (merge) | merge to `main` (owner) and an alert channel | same |
| G-11 | Migration | retry-ledger SQL is DRAFT; never run against a real DB | P1 for production | BLOCKED_OWNER | SQL review | persistence report |
| G-12 | Model-authored provenance in API (S-04) | raw SSE carries unverified model claims | P2 | NOT_STARTED (API-contract decision) | overwrite or strip on unmatched options | security review |
| G-13 | City-stop pause label (S-06) | stop sent as an empty travel pause | P2 | PARTIAL: unsafe redo now refused (P1-A) | product decision | security review |
| G-14 | Local-lane retry (P1-B) | — | — | **IMPLEMENTED_VERIFIED** today | — | regression R1, probe |
| G-15 | City-stop redo (P1-A) | — | — | **IMPLEMENTED_VERIFIED** today | — | regression R2/R3 |
| G-16 | Token usage on Ollama (S-07) | cost and tokens UNKNOWN on the OpenAI-compatible stream | P2 | ACCEPTED_LIMITATION | read native `/api/chat` counters, or `stream_options` | Ollama report |
| G-17 | Evidence-hash portability (E-01) | — | — | **IMPLEMENTED_VERIFIED** (LF-normalised manifest) | — | `run_manifest.json` |
| G-18 | Clinical validation / independent review | none | — | ACCEPTED_LIMITATION (out of scope) | — | — |
| G-19 | Push/merge of today's work | local only | — | BLOCKED_OWNER | owner approval | Git section of the final report |
