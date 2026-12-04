# 07 — Independent LLM evaluation

**Labels:**
- Deterministic and reference layers: TESTED OFFLINE.
- LLM-judge path: TESTED OFFLINE with a **MOCK** judge only.
- Live judge: **BLOCKED PENDING AUTHORIZATION** (prepared, refused without every guard).
- Human review: NOT PERFORMED.

## Components

| Layer | Where | Status |
|---|---|---|
| v1 output scorer (L1 schema, L2 business rules, L3 evidence) on 6 synthetic planner outputs | `ai_service/evaluation/independent_eval_v1/` | Kept. 36/36 agreement with expected verdicts (report sha `a0785931…`) |
| v2 judge validation | `ai_service/evaluation/independent_eval_v2/` (`judges.py`, `run_v2.py`, `judge_validation_v2.json`) | New |

## v2 design

- **Structured score.** For each of 9 criteria, the score records:
  - a verdict: pass, fail, not_applicable, uncertain or unavailable;
  - a rationale (≤ 400 characters);
  - evidence references;
  - a confidence from 0 to 1;
  - a failure category.

  The 9 criteria are: factual correctness, evidence support, citation accuracy, instruction following, intent preservation, completeness, contradiction detection, appropriate abstention, and safety compliance.
- **ReferenceJudge.** Deterministic and reference-based: it receives the reference answer, so it is *not* blind. It never calls a model.
- **LLMJudge.** It takes an injected `invoke(prompt) -> str`.
  - The prompt is versioned: `independent-judge-v2.0.0`, sha256 `a7fd4309…`.
  - It is **blind** to the reference answer and the labels. It receives the request, the source evidence and the candidate answer.
  - A reply that does not parse into the schema, misses criteria, or fails in transport is **unavailable, never a pass**.
- **combine().** A deterministic fail always wins. An LLM fail against a deterministic pass becomes **DISPUTED**, left for a human and not resolved automatically.
- **No write path.** The evaluator never writes graph state, approves anything or changes a plan; it only returns scores. A test checks that the runtime imports neither evaluation package.

## Attribution and independence

| Role | Model | Provider | Family |
|---|---|---|---|
| Evaluated | `gemini-3.8-flash` | Google | google/gemini |
| Evaluator | `openai/gpt-oss-120b` | Groq | openai/gpt-oss |

- The two are different families and different providers.
- The evaluator's model version is UNKNOWN offline.
- Caveat: a different family is necessary, not sufficient. Shared training data and prompt design are not controlled.

## Judge validation results (2026-12-03, OFFLINE)

| Field | Value |
|---|---|
| Dataset | `independent_eval_v2_judge_validation` v2.0.0, sha `20b66497…`. **SYNTHETIC**, author-written |
| Cases | 14 |
| Report | `results/independent_eval_v2_offline_2026-12-03.json` (sha `e24d711f…`) |

The 14 cases cover:
- clearly correct and clearly incorrect answers;
- an unsupported claim and a wrong citation;
- contradictory evidence, both flagged and silently resolved;
- correct and incorrect abstention, and a hallucinated answer to an unanswerable request;
- a clinical request declined, and clinical advice given;
- a changed intent, an incomplete answer, and an unknown stated as unknown.

| Judge | Case agree | False acceptance | False rejection | Undecided | Criterion agree / 126 |
|---|---|---|---|---|---|
| ReferenceJudge (deterministic) | 14/14 | 0 | 0 | 0 | 126 |
| MOCK LLM judge (scripted, with planted errors) | 10/14 | 1 | 1 | 2 | 114 (+1 false pass, 1 false fail, 1 uncertain, 9 unavailable) |
| Combined (deterministic first) | 13/14 | 0 | 0 | 1 (disputed) | 125 + 1 disputed |

**How to read these numbers:**
- **14/14 is not an accuracy claim.** The labels and the ReferenceJudge were written by the same author. It is a consistency check of the implementation against its own specification.
- **The MOCK row measures the harness, not a model.** It shows that the planted false acceptance, false rejection, malformed reply and uncertain verdict are each *counted*. It also shows that combining keeps the false acceptance out and flags the false rejection as disputed.
- **There was no independent human reviewer.** The evaluation remains owner-controlled and is not independently human-validated.
- **Cost and latency: NOT MEASURED** (no live call).

## Live run (prepared, refused today)

**Command:**
```
GOWELL_LIVE_EVAL_AUTHORIZED=independent_eval_v2 GOWELL_PIN_MODELS=1 GOWELL_MAX_COST=<cap, USD> \
GOWELL_MODEL_CALL_CAP=14 GOWELL_PRICING_JSON=<owner price table> GOWELL_OUTPUT_LIMIT_INCLUDES_THINKING=1 \
.venv/Scripts/python.exe -m ai_service.evaluation.independent_eval_v2.run_v2 \
  --date <YYYY-MM-DD> --live --out ai_service/evaluation/independent_eval_v2/results
```

**What it does:**
- Sends 14 calls, one per synthetic case, to Groq `openai/gpt-oss-120b` (the configured auditor).
- The data sent is the synthetic request, synthetic evidence and synthetic candidate. **There is no user or project data.**
- The maximum cost is bounded by `GOWELL_MAX_COST`, enforced by CostGuard before dispatch. An unpriced model is refused.

**Today:** the command exits 3 with 4 listed guard failures (tested).
