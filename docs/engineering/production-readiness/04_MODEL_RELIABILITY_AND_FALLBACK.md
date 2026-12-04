# 04 — Model reliability, qualification and runtime fallback (2026-12-04)

**Status:**
- **Primary:** LIVE_BLOCKED_BY_PROVIDER.
- **Secondary:** LIVE_PARTIAL.
- **Fallback:** INACTIVE (correct).
- **Judge:** LIVE_EXECUTED, no human review.

## Previous live evidence (re-confirmed from raw files; no live call in this sprint)

Source: `ai_service/evaluation/final_architecture_closure_2026_12/live/live_summary_2026-12-04.json`. The raw harness outputs `A/`, `B/` and `judge/` are kept, including the two earlier judge attempts.

| Model | Raw result | Classification |
|---|---|---|
| gemini-3.8-flash (planner A) | 0/27 calls; provider 503 UNAVAILABLE, 504 DEADLINE_EXCEEDED, 429 RESOURCE_EXHAUSTED | **LIVE_BLOCKED_BY_PROVIDER** |
| gemini-3.6-flash (planner B) | 22/27 calls; tool calling and structured output observed; no plan options in 6 runs; quota 429 at the end | **LIVE_PARTIAL** |
| Groq openai/gpt-oss-120b (judge) | attempt 3: 14/14 settled, 13/14 agree, 0 false acceptance, 1 DISPUTED case | **LIVE_EXECUTED**; human review NOT PERFORMED |

**Why no live call was made in this sprint:**
- the sprint rule: do not consume budget against a provider known to be quota-limited;
- the provider state is unchanged, since no quota change is authorised.

The exact re-run commands are in doc 12.

## New: empty-plan diagnosis (Phase D 5.3)

**Problem:** run B could not tell abstention from a defect, because every empty plan was the same NO_OPTIONS failure.

**Change:** the medical node now records a cause code in the workflow error details. The user text is unchanged, because of the B3 UI coupling. The run report and the log get the code too.

| Code | Meaning |
|---|---|
| `no_options_structured_output_missing` | no structured response: format or model failure |
| `no_options_without_kb_lookup` | the planner never consulted the KB: planner behaviour |
| `no_options_abstained_no_approved_evidence` | every KB lookup returned no usable record: **correct abstention** with an empty live KB |
| `no_options_despite_evidence` | records were returned and still no option: planning quality |

**Tests:** `test_empty_kb_abstention_20261204.py`, 10 tests, including the real agent and graph over a real SQLite KB without the gate-neutralising fixture.
- With an empty KB, or with staged-only records, the run is classified as abstention and is **not retried**.
- A planner that skips the KB is **not** called an abstention.
- An invented option over an empty KB is never matched to the catalogue.

**Not concluded:** abstention is safe, but it is **not** planning quality. Planning quality remains unqualified until a live run succeeds with live-approved evidence.

**Harness capture.** The live harness keeps:
- per-call model rows (latency, tokens, error type);
- the step events;
- the run report with the new cause code.

It deliberately does not store raw model text, a privacy decision from earlier sprints. Provider request ids are not exposed by the LangChain Gemini wrapper in the recorded rows, so they are **not available**.

## Fallback rules (re-verified; INACTIVE)

**Current state** (`model_registry.call_time_fallbacks`): **no call-time fallback candidate exists for any role** (planner, verifier, logistics, judge). Registry statuses:

| Model | Status |
|---|---|
| gemini-3.8-flash | NOT_VERIFIED |
| gemini-3.6-flash | NOT_VERIFIED. Partial live evidence does not qualify it. |
| gemini-3.5-flash-lite | PARTIALLY_VERIFIED |
| openai/gpt-oss-120b | NOT_VERIFIED as a planner |

**Existing tests cover the rules:**
- retry only on eligible infrastructure failures;
- no fallback on semantic, evidence or safety failures;
- no switch after streamed output (department tokens are never streamed);
- bounded retry and switch limits;
- unverified status kept;
- the cost guard applies to every attempt (each call reserves separately).

These live in the `runtime_fallback`, `fallback_policy`, `retry_classification` and `model_registry` test modules, which are part of the passing full suite (doc 09).

## Owner actions

| ID | Action |
|---|---|
| OA-03 | Restore Gemini test-project capacity or quota (no billing change is authorised here), then re-run A and B |
| OA-04 | Independent human review of the judge labels |
| OD-PR-04 | Decide whether a correctly diagnosed abstention under an empty live KB is an acceptable pilot outcome |
