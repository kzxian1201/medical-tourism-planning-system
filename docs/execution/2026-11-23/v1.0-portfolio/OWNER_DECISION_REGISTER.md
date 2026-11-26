# Owner Decision Register — GoWell MY v1.0 programme (23–30 Nov 2026)

Authoritative for this programme. Recorded 2026-11-23 from the owner's master brief. **No status below was changed by the executor.** Earlier registers (AUTH-OD-*, OD-A..M, RD-*, RM/AG/SI-D*) remain in force where they do not conflict; they are referenced, not restated.

## 1. Approved

| ID | Decision | How this programme applied it |
|---|---|---|
| OD-01 | Malaysia is the only core destination | Scenario comparison, synthetic RAG corpus and real-data slice are Malaysia-only |
| OD-02 | Support Malaysian residents travelling between states, and international visitors into Malaysia | Both investigated as Scenario A and B (`BUSINESS_SCENARIO_FEASIBILITY_COMPARISON.md`) |
| OD-03 | Outbound Malaysia-to-overseas is out of scope | Not investigated |
| OD-04 | Investigate both scenarios; execute only the one with the most defensible evidence | Weighted comparison with a pre-set threshold; only Scenario A met it, and only as aggregate context data |
| OD-05 | A very small real-world dataset is acceptable if genuine, verifiable and explicitly permitted | One CC BY 4.0 dataset slice (68 rows); nothing else qualified |
| OD-06 | Synthetic data allowed for offline tests and labelled demos; never presented as real | The 9 demo options and the 52-record RAG corpus are labelled synthetic in data and reports |
| OD-08 | Offline evaluation first; live evaluation needs separate approval | All evaluation offline; live scenario AE-39 BLOCKED |
| OD-09 | Preserve RAG v1.2 and Agent Evaluation v1/v1.1 | Hashes frozen by tests (`test_rag_method_eval_v2.py`, `test_agent_eval_v2.py`); no historical file edited |
| OD-10 | RAG Method Evaluation, Agent Evaluation and System Integration Testing stay independent | Separate datasets, runners, reports and counts |
| OD-11 | No unsupported production-ready claims | No report claims production readiness; the reports that make capability claims (executive summary, final acceptance, authentication, limitations register) state the demo/portfolio scope. Not every report carries an explicit scope line |

## 2. Conditional, unresolved or blocked (held as stated)

| ID | Status | Effect in this programme |
|---|---|---|
| OD-07 | **ON HOLD**: B3 browser E2E | Not started. No Firestore write, no B3 session. SIT browser rows BLOCKED |
| OD-12 | Vertical slice chosen after comparing both scenarios | Comparison done; outcome recorded (Scenario A, context-only). Owner may override |
| OD-13 | FYP report data-use statement and `LICENSE` ownership not clarified | Seed data stays "permission NOT ESTABLISHED"; not used as real evidence |
| OD-14 | Provenance of the 7 doctor records unconfirmed | Doctors excluded from every real-data and RAG use |
| OD-15 | T1 real evidence cards only when every condition is met | No provider-level T1 card qualified; only the aggregate slice met the conditions |
| OD-16 | RAG benchmark finalisation depends on a suitable corpus | Comparison run on a **synthetic** corpus; reported as an engineering comparison, not a real-data benchmark |
| OD-17 | Frontend seed-data cleanup needs separate approval | Not touched (`frontend/public/*.json`, `profile/index.tsx` imports unchanged) |
| OD-18 | GitHub visibility unconfirmed | Not changed, not queried |
| OD-19 | Live evaluation needs separate approval | Not run; no external LLM call |

## 3. Decisions still needed from the owner

| # | Decision | Why it matters | Executor recommendation |
|---|---|---|---|
| ND-1 | Lift or keep the hold on B3 (OD-07) | The only test of the frontend–backend join over HTTP after the auth cutover | Run before 27 Nov using the preflight procedure (`REPRODUCIBLE_SETUP_AND_DEMO_GUIDE.md` §5) |
| ND-2 | Clarify the FYP report sentence and `LICENSE` holder (OD-13) | Decides whether any seed data could ever be real evidence | Clarify before citing seed data anywhere |
| ND-3 | Confirm or remove the 7 doctor records (OD-14) | Named people with unsourced ratings | Keep out of the demo |
| ND-4 | Accept the Scenario A context-only outcome (OD-12) | Real data is aggregate only | Accept; show it as a labelled context card, not provider advice |
| ND-5 | Review the RAG v2 and Agent v2 labels | Single-author labels | Owner samples 20 RAG cases and 5 agent scenarios |
| ND-6 | Live evaluation budget and models (OD-19) | L3 rows stay BLOCKED | Decide after the demo |
| ND-7 | Frontend seed cleanup (OD-17) | Old seed data ships in the profile bundle and `public/` | After B3 |
