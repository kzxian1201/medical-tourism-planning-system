# 13 — Limitations and owner authorisation (2026-12-04)

## 1. Limitations that prevent production deployment

| # | Requirement before production | State today |
|---|---|---|
| 1 | Durable persistence | In-memory checkpointer in this configuration. The Postgres paths are untested here (15 skips) |
| 2 | Multi-worker / session correctness | Session registry tested in one process only (SYS-08) |
| 3 | Session deletion and lifecycle | Not evaluated in this sprint |
| 4 | Authentication / authorisation end to end | API-level tests with test identities (SYS-12/13). No real Firebase sign-in E2E |
| 5 | Sensitive-data redaction | Structural redaction tested for the fields in doc 06 §3. Run names and tags are not redacted; the batched upload path is not separately tested. External tracing is off |
| 6 | Live provider compatibility | No model VERIFIED for the planner call shape (structured output + tools) |
| 7 | Live end-to-end planning | Never observed with the current code |
| 8 | Real latency / token / cost evidence | None (doc 10) |
| 9 | Operational monitoring | None deployed. Local run reports only |
| 10 | Data permission and legal review | No rights-approved publisher. Gleneagles-named seed records are kept as unverified context (open governance item, doc 11) |
| 11 | Medical domain review | None |
| 12 | Independent evaluation review | Labels and judges are author-written; no human reviewer |

**Evaluation-specific limitations:**
- 36 answerable retrieval queries and binary author labels. Only HYBRID > BM25 on natural-language queries is supported beyond noise.
- No cross-encoder was measured.
- The agent and system scenarios use scripted models.
- Performance figures come from a mock run on one machine.
- The LangSmith SDK upstream is archived.

## 2. Authorisation matrix

| Item | Offline work | External authorisation required | Status |
|---|---|---|---|
| RAG baseline comparison | Yes | No | **DONE** (doc 02) |
| Keyword diagnosis | Yes | No | **DONE**: strict-AND design on NL input; not a defect |
| TF-IDF comparison | Yes | No (numpy only) | **DONE** |
| Reranker evaluation | Harness, candidates and scorer prepared | **Model download** (~90 MB, Apache-2.0) | **NOT_RUN**: decision DEFER |
| Runtime RAG change | Analysis done | Owner decision if behaviour changes | **No change** (keep BM25) |
| Primary model compatibility | Harness prepared and guarded | Live Google API calls | **BLOCKED: awaiting authorisation** |
| Fallback compatibility | Wired; policy tested | Live Google API calls | **BLOCKED: awaiting authorisation** |
| Actual LLM judge | Prepared and guarded | Live Groq API calls | **BLOCKED: awaiting authorisation** |
| Real Gemini performance | Instrumented | Live API calls and cost | **BLOCKED** (same run as primary compatibility) |
| LangSmith external trace | Gate, redaction and checklist ready | External data transfer | **BLOCKED: awaiting authorisation** |
| Live end-to-end planning | Harness prepared | Live API and data authorisation | **BLOCKED** (same run as primary compatibility) |
| Firebase / deployment | No | Explicit approval | **Not performed** |
| Commit / push / CI | No | Explicit approval | **Not performed** |

## 3. Live activities: exact scope for approval

### L-A. Planner compatibility, fallback-candidate verification, real Gemini latency, tokens and cost, live E2E planning

| Item | Value |
|---|---|
| Test | `ai_service/test/agentic/test_live_bounded_v1_harness.py::test_H3_live_pass`, via `scripts/ram_gated_run.py`. Command: `live_llm_preparation_2026_12/LIVE_EVALUATION_COMMANDS.md` (BM25 line) |
| Models / provider | Google: `gemini-3.8-flash` (primary). Optionally a second experiment with `gemini-3.6-flash` (the fallback candidate) |
| Maximum calls | `max_total_calls` 130 per experiment (harness hard limit 150), `max_scenario_calls` 25 |
| Maximum cost | CostGuard `GOWELL_MAX_COST`: USD 1.50 per experiment, USD 3.00 total. These are planning ceilings from the 2 Dec official prices (expected ≈ USD 0.32 per 130 calls on `gemini-3.8-flash`). A dated price record in `GOWELL_PRICING_JSON` is required |
| Data sent | Synthetic scenario requests from the frozen scenario set (sha `dc7d099e…`), plus knowledge-base records returned by tools (seed data, governance-filtered: no KPJ, no doctors) |
| Data excluded | Real patient data, secrets, the withheld records, evaluation labels |
| Expected evidence | Per-call run reports (actual model, tokens, TTFT where streamed, estimated cost with price provenance); scenario outcomes; harness report |
| Pass | ≥1 complete journey with a valid structured plan through tool use. Then record `structured_with_tools = VERIFIED` for that model in `model_registry.py`, with the evidence path. For the fallback candidate, this is what activates runtime fallback |
| Fail | CostGuard stop, invalid structured output, or a call-cap stop → record as is. The registry stays UNVERIFIED |

### L-B. Independent LLM judge

| Item | Value |
|---|---|
| Test | `independent_eval_v2.run_v2 --live` over 14 synthetic cases (doc 07 §4) |
| Model / provider | Groq `openai/gpt-oss-120b` |
| Maximum calls | 14 (`GOWELL_MODEL_CALL_CAP=14`; the run refuses otherwise) |
| Maximum cost | Owner cap via `GOWELL_MAX_COST`, e.g. USD 0.05, with a dated Groq price record |
| Data sent | Synthetic cases only (SYN-* ids), no reference answers |
| Data excluded | Labels, runtime knowledge base, user data |
| Expected evidence | `independent_eval_v2_live_<date>.json` |
| Pass | 14/14 parseable; combined false acceptance = 0; every disagreement listed for human review |
| Fail | Any guard refusal, more than 2 unavailable replies, or any combined false acceptance |

### L-C. LangSmith external trace smoke test

| Item | Value |
|---|---|
| Test | One demo journey (`GOCARE_DEMO_MODE=1`, **no LLM call**) with the five gate variables set (doc 06 §6) |
| Provider | LangSmith, in an owner workspace, project `gowell-smoke` |
| Maximum calls | One journey ≈ 20–40 runs. Model calls: 0 |
| Maximum cost | 0 for models; within the LangSmith free tier |
| Data sent | Run names, types, timings and tags; redacted shapes; allow-listed metadata; error class names |
| Data excluded | Prompts, outputs, tool arguments, exception messages, token text |
| Expected evidence | Startup log with no blockers; a screenshot or export of one trace tree showing only redacted shapes |
| Pass | The trace was received, and no free text, e-mail or name appears anywhere |
| Fail | Any unredacted content → delete the project and keep tracing off |

### L-D. Cross-encoder download (local; no API)

| Item | Value |
|---|---|
| Model | `cross-encoder/ms-marco-MiniLM-L6-v2` (Apache-2.0, ~90 MB ONNX). Downloaded once into a local folder |
| Calls | 0 API calls; about 2,800 local pair scorings |
| Cost | None |
| Commands | `rerank_scores.py` in the isolated dense venv, then `run_ablation.py --rerank-scores` (doc 03 §2) |
| Pass to adopt | Pipeline F beats E on nDCG@3, with more queries improved than degraded, at an owner-accepted added latency |

### L-E. Non-model owner actions

1. A throwaway Postgres URI (`GOCARE_TEST_POSTGRES_URI`) to run the 15 persistence skips.
2. A decision on the Gleneagles-named seed records: keep as unverified, or withhold like KPJ.
3. A decision on whether invalid structured output gets one recovery attempt (OD-4 today: terminal).
4. Review and commit (owner rule: no AI co-author trailer), then CI.
5. An independent human reviewer for the retrieval labels (`ground_truth_review_sheet.csv`) and the judge labels.
