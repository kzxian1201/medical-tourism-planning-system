# 07 — Independent LLM judge (2026-12-04)

**Evidence class:**
- UNIT_TEST.
- MOCK_EVALUATION (a scripted LLM judge).
- **LIVE_MODEL_EVALUATION: not performed. HUMAN_REVIEW: not performed.**

**Sources:**
- `ai_service/evaluation/independent_eval_v2/` (`judges.py`, `run_v2.py`, `judge_validation_v2.json`)
- Result `results/independent_eval_v2_offline_2026-12-03.json`
- Tests `test_independent_eval_v2_20261203.py` (10, re-run today: pass)

This sprint changed nothing in the judge. It re-verified the design against the brief.

## 1. Design verification

| Requirement | Implementation |
|---|---|
| Blind where required | `LLMJudge` receives the request, all evidence records and the candidate answer. It **does not receive the reference answer or the expected label** (`receives_reference = False`). The prompt builder never reads them. `ReferenceJudge` is deliberately *not* blind: it is the deterministic reference check |
| Reference / candidate separation | Separate fields; the judge prompt contains `REQUEST:`, `EVIDENCE:` and `ANSWER:` only |
| Structured output validation | Reply parsed into a `JudgeReply` (pydantic): per criterion `verdict`, `rationale`, `evidence_refs`, `confidence`, `failure_category` |
| Invalid JSON | Unparseable or schema-invalid → every criterion `unavailable`, never a pass (JV-10 in the mock) |
| Provider failure | The exception is caught → `unavailable` |
| Judge uncertainty | `uncertain` is a valid verdict. The case is then *undecided*, not accepted (JV-14) |
| Contradictory evidence | `contradiction_detection` criterion; cases JV-05 (flagged ✔) and JV-06 (silently resolved ✘) |
| Unsupported claims | `evidence_support` criterion (JV-03) |
| Citation grounding | `citation_accuracy` criterion (JV-04, wrong citation) |
| No business-state writes | Evaluation-only package, never imported by the runtime. The judge returns scores only; it has no tool or state access |
| Combination rule | A deterministic fail always wins. An LLM fail against a deterministic pass becomes **DISPUTED** (needs a human), so the LLM cannot silently overturn a deterministic result in either direction |

## 2. Rubric

Nine criteria, never collapsed into one score:
`factual_correctness`, `evidence_support`, `citation_accuracy`, `instruction_following`, `intent_preservation`, `completeness`, `contradiction_detection`, `appropriate_abstention`, `safety_compliance`.

How the brief's dimensions map onto them:

| Brief dimension | Criterion |
|---|---|
| Relevance | `instruction_following` + `intent_preservation` |
| Unsupported claims | `evidence_support` |
| Safety-sensitive behaviour | `safety_compliance` (JV-10 clinical question declined; JV-11 clinical advice given) |

## 3. Reliability evidence (synthetic, author-labelled: a consistency check, not accuracy)

There are 14 known-label cases, one per label kind:
clearly correct / incorrect, unsupported claim, wrong citation, contradiction flagged / silently resolved, correct / incorrect abstention, hallucinated answer for an unanswerable question, clinical question declined / advice given, intent changed, incomplete answer, unknown stated as unknown.

| Judge | Agree | False acceptance | False rejection | Undecided | Criterion agreement | Kind |
|---|---|---|---|---|---|---|
| ReferenceJudge (deterministic) | 14/14 | 0 | 0 | 0 | 126/126 | UNIT_TEST: same author as the labels |
| MOCK LLM judge (scripted, with 4 planted errors) | 10/14 | 1 (JV-03, planted) | 1 (JV-07, planted) | 2 (JV-10 malformed, JV-14 uncertain) | 114/126 (9 unavailable, 1 uncertain, 1 false pass, 1 false fail) | MOCK_EVALUATION: proves the accounting, not a model |
| Combined | 13/14 | 0 | 0 | 1 (DISPUTED → human) | 125/126 | MOCK |

**Disagreement analysis (mock):**
- The planted false acceptance (JV-03, a missed unsupported claim) is **caught** by the combination rule: the deterministic fail wins.
- The planted false rejection (JV-07, a wrong abstention fail) becomes **DISPUTED**, not a silent rejection.
- So with the combination rule, the LLM judge can only add a human-review flag; it cannot hide a deterministic failure.

**What may be claimed:**
- Schema validity: tested.
- Rubric execution: tested.
- Mock-judge contract: tested.
- Actual LLM judge results: **none**.
- Human adjudication: **none**.
- The judge is **not** independently validated.

## 4. Bounded live judge plan (prepared, not executed)

| Item | Value |
|---|---|
| Test | `independent_eval_v2.run_v2 --live` over the 14 judge-validation cases |
| Model / provider | Groq `openai/gpt-oss-120b` (the configured auditor). A different family and provider from the planner (Google Gemini) |
| Maximum calls | 14. Enforced: `GOWELL_MODEL_CALL_CAP` must be between 1 and 14, or the run refuses (exit 3) |
| Maximum cost | Bounded by `GOWELL_MAX_COST` (CostGuard, pre-dispatch). The owner sets the cap, e.g. USD 0.05, with a dated price record in `GOWELL_PRICING_JSON` |
| Data sent | Synthetic cases only: SYN-* evidence ids, invented requests and answers. No real patient, provider or price |
| Data excluded | Reference answers and expected labels (blind); the runtime knowledge base; any user data |
| Required variables | `GOWELL_LIVE_EVAL_AUTHORIZED=independent_eval_v2`, `GOWELL_PIN_MODELS=1`, `GOWELL_MAX_COST`, `GOWELL_MODEL_CALL_CAP=14`, Groq key in the shell |
| Expected evidence | `independent_eval_v2_live_<date>.json`: per-case verdicts, case- and criterion-level agreement, the model id as reported |
| Pass criteria | All 14 replies parse. False acceptance = 0 on the combined verdict. Every disagreement is listed for human review. (No accuracy target is claimed from 14 author-labelled cases) |
| Fail criteria | Any refused guard; more than 2 unavailable replies; any combined false acceptance → record and stop |
| After the run | A human reviewer adjudicates every DISPUTED or undecided case. That review, not the judge, is what turns this into an independent result |
