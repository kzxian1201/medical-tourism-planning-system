# 14 — Final closure decision (2026-12-04)

## Decision: `ENGINEERING_CLOSED_LIVE_VALIDATION_PENDING`

All required local engineering and governance work is complete and tested offline. Live model, judge and external-trace validation are blocked only by authorisation that this instruction did not give. `ENGINEERING_CLOSED` would imply live validation that was not performed.

## Acceptance criteria

| # | Criterion | Met | Evidence |
|---|---|---|---|
| 1 | Three Gleneagles records excluded from Active Runtime Retrieval | Yes | doc 02 |
| 2 | KPJ and doctor protections intact | Yes | doc 03 §5 |
| 3 | Cross-Encoder executed, or its blocker documented | Executed | doc 05 |
| 4 | Evidence-based RAG decision | Yes: keep BM25 | docs 04, 06 |
| 5 | No unverified model treated as compatible | Yes | doc 07 |
| 6 | LangSmith redaction has offline end-to-end evidence | Yes: HTTP boundary, defect fixed | doc 08 |
| 7 | Judge, Agent and Whole-System distinguish mock from live | Yes | docs 09, 10 |
| 8 | All available offline regression completed | Yes | doc 12 |
| 9 | Package and manifest generated | Yes | `MANIFEST.sha256` |
| 10 | Closure status and owner actions explicit | Yes | below |

## Owner-action matrix

| Item | Status | Evidence | Remaining owner action |
|---|---|---|---|
| Gleneagles runtime exclusion | EXCLUDED_PENDING_RIGHTS_CLEARANCE; tested on 4 strategies and every reader | doc 02 | Record permission if Gleneagles is to be used (O-2). Decide on the output guard for restricted providers (O-3). |
| KPJ exclusion | PROHIBITED; unchanged and passing | doc 03 | File the INC-01 primary record (O-4) |
| Doctor data isolation | Category withheld; unchanged and passing | doc 03 | None |
| RAG methodology | Complete: 6 first stages + cross-encoder, significance stated | doc 04 | Independent label review (O-7) |
| Cross-Encoder | Executed; **DEFER** | doc 05 | None now. Revisit with a rights-cleared corpus. |
| Runtime retrieval decision | BM25 kept; 0 eligible records today | docs 03, 06 | Supply rights-cleared runtime data (O-1) |
| Planner model compatibility | UNVERIFIED; `LIVE_COMPATIBILITY = NOT_RUN_OWNER_AUTHORIZATION_REQUIRED` | doc 07 | Authorise L-A |
| Runtime fallback | Wired, inactive (no VERIFIED candidate). Structural failures never fall back. | doc 07 | Authorise L-A; a model may be marked VERIFIED only from that evidence |
| LangSmith redaction | Offline HTTP-boundary verified; name, tag and serialized leak fixed | doc 08 | None |
| External LangSmith trace | NOT RUN | doc 08 | Authorise L-C |
| Independent Judge | Offline verified; live NOT RUN | doc 09 | Authorise L-B |
| Agent evaluation | Scripted 16/16 AG scenarios PASS | doc 10 | None (live depends on L-A) |
| Whole-System evaluation | Scripted SYS-01..13 PASS; SYS-14 limitation | doc 10 | Durable persistence is out of scope |
| Actual LLM performance | NOT_MEASURED | doc 11 | Authorise L-A |
| Token / cost evidence | NOT_MEASURED; no verified prices | doc 11 | Provide a dated price table with L-A |
| Regression | Backend 3477/16/0; FE 340; tsc 0; build OK; contract no drift | doc 12 | Commit decision (nothing committed) |
| Production readiness | **NO-GO**: empty eligible KB, in-memory persistence, live validation pending | docs 03, 13 | Data rights (O-1), live runs, persistence |

## External authorisation blockers vs engineering defects

- **External authorisation blockers:** L-A (Gemini), L-B (Groq Judge), L-C (LangSmith upload).
- **Owner data and rights decisions:** O-1 to O-7.
- **Open engineering defects:** none known. The one defect found this sprint, trace name, tag and serialized leakage, was fixed and regression-tested.
