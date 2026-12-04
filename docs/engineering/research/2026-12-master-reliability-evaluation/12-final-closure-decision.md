# 12 — Final closure decision (2026-12-03)

## Decision: **ENGINEERING-CLOSED — LIVE VALIDATION PENDING OWNER AUTHORIZATION**

All offline engineering in the sprint is implemented, tested and documented. What remains needs live provider calls, external tracing, Firebase or a commit, and none of those is authorised. Nothing here is live-verified or production-ready.

## Acceptance criteria (sprint §11)

| Criterion | State | Evidence |
|---|---|---|
| Registry represents verification status accurately | ✅ | doc 02; manifest `model_registry_2026-12-03.json` |
| Primary configuration validly represented | ✅ | `gemini-3.8-flash` STABLE, NOT_VERIFIED for the planner (doc 02) |
| Fallback eligibility explicit | ✅ | VERIFIED-only; decision table (doc 03) |
| Runtime fallback implemented and deterministically tested, or blocker documented | ✅ both | Wired into medical and logistics; 19 tests. Activation blocker: no VERIFIED candidate |
| No unsafe switching after streamed output | ✅ | Department tokens hidden; visibility gate tested |
| Model failure and recovery traceable | ✅ | Ledger `fallback`, `retry_detail.fallback_applied`, run-report flags |
| LangSmith dependency security reviewed | ✅ | doc 04 (5 advisories) |
| Compatible dependency state | ✅ | 0.8.18; `pip check` clean; 3341 tests pass |
| Redaction tested | ✅ | `test_observability_20261203.py` |
| Trace schema implemented | ✅ | Run report v2 + TTFT + provenance |
| Actual vs estimated tokens and cost distinguished | ✅ | `usage_source`, `cost_kind`, `provider_reported_cost` |
| External tracing disabled unless authorised | ✅ | Five-condition gate; stricter than before |
| RAG compared fairly | ✅ | doc 05 (reproduces frozen results) |
| Agent evaluation suite | ✅ | doc 06 (14 categories covered) |
| Independent evaluator separated | ✅ | Blind LLM judge, no write path, deterministic-first combine (doc 07) |
| Whole-system failure scenarios | ✅ | doc 08 (10 scenarios, 12 invariants) |
| Performance framework | ✅ | doc 09 |
| Reproducible and traceable | ✅ | Commands, hashes, dated outputs; `manifests/SHA256SUMS.txt` |
| Backend / frontend / build / SSE | ✅ | doc 10 |
| No unexplained increase in skips | ✅ | 16 → 16 |
| Provenance preserved; no restricted evidence reintroduced | ✅ | No KPJ or Gleneagles in the corpus; runtime governance tests pass |
| Synthetic data labelled | ✅ | `provenance` fields in v1 and v2 datasets |
| No fabricated live results | ✅ | Every live row reads NOT AVAILABLE or BLOCKED |
| No sensitive data in reports or traces | ✅ | `test_15`, redaction tests |
| No commit or push | ✅ | Working tree only |

## H. Remaining owner actions (only what requires the owner)

1. **Authorise a bounded live compatibility run** for the planner call shape on `gemini-3.8-flash`, and optionally `gemini-3.6-flash`:
   - Use the existing harness (`live_llm_preparation_2026_12/LIVE_EVALUATION_COMMANDS.md`).
   - Set a model-call cap and `GOWELL_MAX_COST`.
   - Supply a dated price table in `GOWELL_PRICING_JSON`, using the records format.
   - The calls send synthetic scenario data to Google.
   - Outcome: a model can be marked VERIFIED in `model_registry.py` with that evidence, which is what lets runtime fallback activate.
2. **Authorise the live independent judge**: 14 calls to Groq `openai/gpt-oss-120b`, synthetic data only, capped by `GOWELL_MAX_COST`. The command is in doc 07.
3. **Decide on external tracing.** If wanted, set the five conditions in an isolated shell and run the smoke procedure in doc 04.
4. **Provide a throwaway Postgres URI** (`GOCARE_TEST_POSTGRES_URI`) to run the 15 skipped persistence tests, including the retry-ledger migration with the new optional field.
5. **Decide whether invalid structured output should get one retry or fallback**, instead of being terminal under OD-4.
6. **Review and commit** the working tree (owner rule: no AI co-author trailer), then let CI run.
7. **Optional: an independent human reviewer** for the RAG labels and the judge-validation labels.
