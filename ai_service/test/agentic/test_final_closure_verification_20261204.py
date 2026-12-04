# ai_service/test/agentic/test_final_closure_verification_20261204.py
"""Final closure sprint (2026-12-04), Phases E and G: direct checks of rules that earlier tests covered only through
aggregate counts. Offline; no model, no network.

* Judge (independent_eval_v2.judges.combine / acceptable): a deterministic failure is never overturned by an LLM pass;
  an LLM failure against a deterministic pass is DISPUTED and leaves the case undecided (human review); an LLM
  uncertain or unavailable verdict never becomes a pass by itself.
* Model registry and fallback: no candidate is VERIFIED for any configured role, so no call-time fallback can activate
  (LIVE_COMPATIBILITY = NOT_RUN_OWNER_AUTHORIZATION_REQUIRED); invalid structured output never falls back.
"""
from __future__ import annotations

import pytest

from ai_service.evaluation.independent_eval_v2 import judges as j
from ai_service.src.agentic import model_registry as mr
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph import fallback_policy as fp


def _scores(**verdicts):
    return [j.CriterionScore(criterion=c, verdict=v, rationale="t") for c, v in verdicts.items()]


C = j.CRITERIA[0]


@pytest.mark.parametrize("det, llm, combined, accept", [
    (j.FAIL, j.PASS, j.FAIL, False),              # deterministic failure wins
    (j.PASS, j.FAIL, j.DISPUTED, None),           # disagreement: disputed, undecided, human review
    (j.NA, j.FAIL, j.DISPUTED, None),
    (j.PASS, j.PASS, j.PASS, True),
    (j.PASS, j.UNCERTAIN, j.PASS, True),          # LLM uncertainty adds no verdict; the deterministic pass stands
    (j.PASS, j.UNAVAILABLE, j.PASS, True),        # provider failure adds no verdict either
    (j.FAIL, j.UNAVAILABLE, j.FAIL, False),
])
def test_combine_precedence(det, llm, combined, accept):
    out = j.combine(_scores(**{C: det}), _scores(**{C: llm}))
    assert out == {C: combined} and j.acceptable(out) is accept


@pytest.mark.parametrize("verdict", [j.UNCERTAIN, j.UNAVAILABLE, j.DISPUTED])
def test_an_llm_only_uncertain_unavailable_or_disputed_case_is_undecided(verdict):
    assert j.acceptable({C: verdict}) is None


def test_no_configured_model_is_verified_for_its_role_so_no_fallback_can_activate():
    config = AppConfig().models          # code defaults (no environment override)
    for role in ("planner", "curator", "verifier", "auditor"):
        candidates = [("google" if "gemini" in m else "groq", m)
                      for m in [getattr(config, f"{role}_primary")] + list(getattr(config, f"{role}_fallbacks"))]
        assert mr.call_time_fallbacks(role, candidates[1:]) == [], role
        for provider, model_id in candidates:
            record = mr.REGISTRY.get((provider, model_id))
            assert record is not None and record.compatibility(role) is not mr.CapabilityStatus.VERIFIED, model_id
    assert "no_verified_fallback_candidate" in fp.current_blockers(
        {"planner": [("google", config.planner_primary)] + [("google", m) for m in config.planner_fallbacks]})


def test_invalid_structured_output_never_falls_back_on_the_real_registry():
    from ai_service.src.agentic.models.retry import AttemptFailure, FailureKind, RetryRecord
    record = RetryRecord(operation="medical", attempts=1, first_started_at=0.0, retry_pending=True, outcome=None,
                         failures=[AttemptFailure(attempt=1, kind=FailureKind.TERMINAL, reason="invalid_output",
                                                  error="x")])
    d = fp.decide(record, role="planner", candidates=[("google", "gemini-3.8-flash"), ("google", "gemini-3.6-flash")],
                  partial_output_visible=False)
    assert not d.use_fallback and d.reason == "structural_failure_never_falls_back"
