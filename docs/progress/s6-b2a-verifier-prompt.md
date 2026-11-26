# S6-B2-A — Verifier prompt / schema alignment: acceptance record

Part of the S6-B2 phase (branch `overhaul/2026-11`). Base: `045948d`. Not committed: the changes are in
the working tree on top of `045948d`, together with the earlier uncommitted P01, S6-B0 and S6-B1 work
(S6-B1 accepted 2026-11-12, see `s6-b1-medical-recovery.md`).

**Status: ACCEPTED** by the project owner on 2026-11-12. This round changes the travel verifier's
instructions only. It is not clinical validation and not a statement of production readiness.

## Problem (read-only audit, 2026-11-12)
The travel verifier prompt did not match the structured output the model is held to
(`VerificationOutput` → `ModelVerdict`): it asked for an `is_valid` boolean that is not a schema field
and explained none of the five decisions. It told the model to assume missing dates and locations were
fine and PASS, asked it to judge medical recovery itself (the "Fly-Safe Rule") although recovery is a
system-owned check (S6-B1), and contained never-filled placeholders and a reference to a non-existent
final auditor.

## Change
- `ai_service/src/agentic/prompt/verification_prompt.txt` (rewritten):
  - describes the real schema: `verdict` with `decision`, `violations` (`policy`, `rule`, `severity`,
    `message`, `field`, `retryable`, `human_review_required`), `evidence_gaps`, `confidence`,
    `feedback`; `message`/`error` are left empty;
  - the five decisions `pass`, `revise`, `block`, `human_review`, `incomplete`, and the four severities,
    as the existing `accept_verdict()` applies them; `pass` only while no evidence gap remains;
  - missing, unclear or contradictory evidence is an evidence gap, never a pass;
  - medical recovery is checked by the system before the verifier runs; the model does not assess
    recovery, treatment timing, medical suitability or fitness to fly and cannot override that check;
  - evidence-based checks only (no airport-code knowledge); location and departure are required;
  - budget: checked only when the user gave one (a missing budget is not a gap); a plain-number budget
    is USD, which never sets a cost's currency; flight `total_cost` and hotel `total_cost_estimate`
    only (no total from `cost_per_night`); missing costs, missing or ambiguous currencies and a currency
    mismatch are budget evidence gaps; no conversion; satisfied only with both costs, one established
    currency and a total within budget;
  - stated needs: checked only against attributes present in the data; a contradiction is a violation;
    an unconfirmed need is neither a violation nor a gap and does not by itself prevent `pass`, but
    `feedback` must name each unconfirmed need and must not claim everything was verified.
- `ai_service/src/agentic/agents/verification_agent.py`: the travel scope rules only (flight connects
  origin and destination country as established from the data; hotel in the medical destination city;
  a detail a required check needs but cannot establish is an evidence gap, never a pass). The medical and
  logistics scope rules, prompt assembly and the agent's input/parsing are unchanged.
- `ai_service/test/agentic/test_s6b2a_verifier_prompt.py` (new): 49 offline tests on the assembled
  production prompt (built by `VerificationAgent` with the model factory and `create_agent` stubbed) and
  the real structured-output schema, including a schema snapshot.

Unchanged: `VerificationOutput`/`ModelVerdict` and every schema or generated contract, `accept_verdict()`,
`_usable_verdict`, `_safe_dump`, `_prepare_verification_data` and the verifier input, recovery models,
checker and routing, `is_pass_for()`, S4 timeout/retry, S5, HITL/session behaviour, frontend, dependencies.

## Test evidence (2026-11-12)
- B2-A tests: 49/49. Against the original HEAD prompt, 25 of the then-32 tests fail on assertions (no
  setup errors); against each intermediate wording, the tests added for the next amendment fail.
- Backend `python -m pytest`: 1020 passed, 0 failed, 9 skipped (need `GOCARE_TEST_POSTGRES_URI`),
  8 xfailed (known gaps), 0 XPASS. Frontend `node --test`: 210/210. `tsc --noEmit`,
  `scripts/gen_frontend_types.py --check`, `git diff --check`: clean.

## Known limitations (accepted)
- Strict by design: real sessions carry no medical destination, so the location check is an evidence gap
  (INCOMPLETE) until B2-B passes validated medical context; airport-code matches likewise stay gaps
  until validated city/country context exists.
- Hotel totals and flight prices depend on the travel planner and data sources (outside B2-B).
- `Money.currency` defaults to USD in the models, so a defaulted currency looks like a stated one.
- The provenance/datetime serialization defect in the verifier input is reserved for B2-B; the
  "Retry the verification" wording for deterministic failures is a separate scope.
- Offline checks only: no real Gemini/Groq calls, so model compliance with the prompt is not verified.

## Next
B2-B (medical context transfer) starts only after its scope and implementation prompt are separately
approved.
