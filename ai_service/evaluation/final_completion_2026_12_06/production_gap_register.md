# Production gap register (2026-12-06)

**Status vocabulary:** IMPLEMENTED_VERIFIED / PARTIAL / BLOCKED_OWNER / BLOCKED_EXTERNAL / NOT_STARTED / ACCEPTED_LIMITATION.

**Overall:** GoWell MY is an **engineering demonstration with staged evaluation**. It is **not** production-ready and **not** a production deployment.

| ID | Area | Gap | Priority | Status | What closes it | Evidence |
|---|---|---|---|---|---|---|
| G-01 | Model qualification | 0 models `QUALIFIED_FOR_PRODUCTION`; hosted evaluation not authorised; `llama3.2:1b` is `EVALUATED_NOT_APPROVED` and plans poorly | P0 for production | BLOCKED_OWNER | owner-authorised hosted evaluation under `live_bounded_v1`, then qualification | `ollama_local_llm_evaluation.md` |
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
| G-12 | Model-authored provenance in API (S-04) | — | — | **IMPLEMENTED_VERIFIED** (pass 3: quarantined to audit fields) | — | `agent_safety_closure.md` §1 |
| G-13 | City-stop pause label (S-06) | — | — | **IMPLEMENTED_VERIFIED** (pass 3: medical stop, composer closed, free text held) | — | `agent_safety_closure.md` §2 |
| G-14 | Local-lane retry (P1-B) | — | — | **IMPLEMENTED_VERIFIED** today | — | regression R1, probe |
| G-15 | City-stop redo (P1-A) | — | — | **IMPLEMENTED_VERIFIED** today | — | regression R2/R3 |
| G-16 | Token usage on Ollama (S-07) | cost and tokens UNKNOWN on the OpenAI-compatible stream | P2 | ACCEPTED_LIMITATION | read native `/api/chat` counters, or `stream_options` | Ollama report |
| G-17 | Evidence-hash portability (E-01) | — | — | **IMPLEMENTED_VERIFIED** (LF-normalised manifest) | — | `run_manifest.json` |
| G-18 | Clinical validation / independent review | none | — | ACCEPTED_LIMITATION (out of scope) | — | — |
| G-19 | Push/merge of today's work | local only | — | BLOCKED_OWNER | owner approval | Git section of the final report |

| ID | Area (pass 3) | Gap | Priority | Status | What closes it | Evidence |
|---|---|---|---|---|---|---|
| G-20 | MCP-to-agent integration | — | — | **IMPLEMENTED_VERIFIED**, opt-in (off unless `EXTERNAL_TOOLS=live` and `GOWELL_MCP_FETCH_PYTHON` are set; hosts limited by `EXTERNAL_TOOLS_ALLOW`) | — | `mcp_agent_integration.md` |
| G-21 | Free text at ended-run pauses | — | — | **IMPLEMENTED_VERIFIED** (found by the local LLM pass) | — | `agent_safety_closure.md` §2a |
| G-22 | Provider error typing (S-05/S-08) | — | — | **IMPLEMENTED_VERIFIED** with real calls | — | same §3 |
| G-23 | Pushed hostname / username / gsessionid | current tree redacted (ER-REDACT-2026-12-06); originals remain in pushed history | P3 | PARTIAL: history rewrite is BLOCKED_OWNER | owner decides on a history rewrite (not recommended) | `security_redaction/` |
| G-24 | Local model tool use | the 1B model made 0 MCP tool calls in 2 prompts | P3 | ACCEPTED_LIMITATION | a qualified model | MCP probe |
| G-25 | Unknown `SKYSCANNER_API_KEY` | in the local `.env` only; never read by any revision of the code (settings ignore unknown keys); origin unknown; never in Git | P3 | BLOCKED_OWNER | owner confirms provenance, or removes it | `provider_evaluation_matrix.md` |
| G-26 | `SKYSCANNER_COOKIE` (about 4.9 KB) | read by `search_flights_tool` and sent as a **URL query parameter** to RapidAPI on every flight search; a browser cookie as a credential is fragile and may breach provider terms; no flight call has been made | P2 | BLOCKED_OWNER | owner decides whether to remove it before flights are enabled; never in Git | same |
