# 09 — Independent Judge: final verification (2026-12-04)

**Evidence class:** offline.
- The deterministic reference judge is scored against known labels.
- The LLM-judge path runs with a **scripted mock**.
- **No live Judge call was made. Live Judge scores: NOT RUN.**

**Implementation:** `ai_service/evaluation/independent_eval_v2/judges.py` and `run_v2.py`, unchanged in this sprint.

## Required properties

| Property | Status | Evidence |
|---|---|---|
| Judge receives no reference answers or expected labels | Met: the LLM prompt is built without the reference | `test_judge_prompt_is_blind_to_the_reference` |
| Reference evaluator and LLM judge are separate | Met: `ReferenceJudge` is deterministic and never calls a model; the LLM judge is a separate class | module structure; `test_reference_judge_matches_every_known_label` |
| Structured output validation enforced | Met: the reply is parsed into the score schema; a missing criterion is `unavailable` | `test_every_score_has_the_structured_fields` |
| Invalid JSON is not a pass | Met | `test_unusable_llm_reply_is_unavailable_never_pass` |
| Provider failure → unavailable | Met | `test_transport_failure_is_unavailable` |
| Uncertainty stays undecided | Met. An `uncertain` (or `unavailable` / `disputed`) verdict makes the case undecided, not accepted. Against a deterministic *pass*, an LLM `uncertain` adds no verdict and the deterministic pass stands. It is never converted into an LLM pass. | `test_an_llm_only_uncertain_unavailable_or_disputed_case_is_undecided`, `test_combine_precedence` (new) |
| Contradictory evidence detected | Met: `contradiction_detection` fails when a conflict field is not flagged or one value is stated anyway | `judges.py` deterministic criteria; JV fixtures |
| Citation accuracy | Met: citations must exist and be the supporting record | `citation_accuracy` criterion |
| Unsupported claims penalised | Met: `evidence_support` fails a claim with no supporting citation | JV-03 (mock false acceptance is counted, not hidden) |
| No business-state write capability | Met: judges never mutate the case | `test_judges_never_mutate_the_case` |
| Deterministic failure cannot be overridden | Met: deterministic FAIL wins over an LLM PASS | `test_combine_precedence` (new, direct); combined `false_acceptance == 0` (existing) |
| Disagreement → DISPUTED → human review | Met: an LLM FAIL against a deterministic PASS or N/A is DISPUTED, and `acceptable()` returns None | `test_combine_precedence` (new); combined `disputed == 1` (existing) |
| Live mode guarded | Refused without every guard | `test_live_mode_is_refused_without_every_guard` |

**Tests:** independent eval v2 10/10, plus 9 new precedence tests in `test_final_closure_verification_20261204.py`. All pass in the full run.

## Not claimed

- No live Judge (Groq) call. L-B, 14 calls, needs owner authorisation.
- No independent human review. All labels and judge fixtures are author-written or AI-assisted. A same-author synthetic check is **not** an independent human review.
