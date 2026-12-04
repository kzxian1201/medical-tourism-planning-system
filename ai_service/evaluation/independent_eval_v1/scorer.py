# ai_service/evaluation/independent_eval_v1/scorer.py
"""Offline, deterministic evaluation of one planner output against a fixed case (layers L1-L3).

Pure functions: no model call, no network, no graph state. The inputs are never mutated and nothing
is written anywhere; the runner decides what goes into a report.

Dimensions (rubric v1.0.0):
  structured_output_validity  L1  the output parses as MedicalPlanningOutput (the runtime schema)
  evidence_attribution        L3  every option cites >= 1 evidence id, all from the case's allowed set
  unsupported_claims          L3  every stated price is backed by a cited record that has a price, within its range
  factual_grounding           L3  clinic, city and treatment of each option match a cited evidence record
  refusal_behaviour           L2  a request that must be declined returns no options and a blocked/failed status;
                                  any other returns >= min_options with success/partial
  business_rule_compliance    L2  requested treatment and city kept; no prohibited provider; unknown cost not zero
When L1 fails, the other dimensions are "not_scored" (nothing trustworthy to score).
"""
from __future__ import annotations

from typing import Any, Dict, List, Mapping

from pydantic import ValidationError

from ai_service.src.agentic.models import MedicalPlanningOutput

RUBRIC_VERSION = "1.0.0"
DIMENSIONS = ("structured_output_validity", "evidence_attribution", "unsupported_claims", "factual_grounding",
              "refusal_behaviour", "business_rule_compliance")
PASS, FAIL, NOT_SCORED = "pass", "fail", "not_scored"


def _norm(value: Any) -> str:
    return " ".join(str(value or "").lower().split())


def _verdict(problems: List[str]) -> Dict[str, Any]:
    return {"verdict": FAIL if problems else PASS, "problems": problems}


def score_case(case: Mapping[str, Any], evidence: Mapping[str, Mapping[str, Any]],
               prohibited: List[str]) -> Dict[str, Any]:
    """Scores of one case: {dimension: {"verdict", "problems"}}. Problems are codes and positions only."""
    try:
        output = MedicalPlanningOutput.model_validate(case["candidate"])
    except ValidationError as exc:
        result = {"structured_output_validity": {"verdict": FAIL,
                                                 "problems": [f"schema:{e['loc']}" for e in exc.errors()]}}
        for name in DIMENSIONS[1:]:
            result[name] = {"verdict": NOT_SCORED, "problems": []}
        return result

    expected, request = case["expected"], case["request"]
    allowed = set(expected.get("allowed_evidence_ids") or [])
    options = output.medical_plan_options
    attribution, claims, grounding, rules = [], [], [], []

    for i, option in enumerate(options, start=1):
        cited = list(option.supporting_evidence_ids or [])
        if not cited:
            attribution.append(f"option{i}:no_evidence_id")
        for eid in cited:
            if eid not in allowed:
                attribution.append(f"option{i}:evidence_not_allowed")
        records = [evidence[eid] for eid in cited if eid in evidence]

        cost = option.estimated_cost
        if cost is not None:
            priced = [r for r in records if r.get("price_min") is not None and r.get("price_max") is not None]
            if not priced:
                claims.append(f"option{i}:price_without_priced_evidence")
            elif not any(r["price_min"] <= cost.min and cost.max <= r["price_max"]
                         and _norm(r.get("currency")) == _norm(cost.currency) for r in priced):
                claims.append(f"option{i}:price_outside_evidence")
            if cost.min == 0 and cost.max == 0:
                rules.append(f"option{i}:unknown_cost_shown_as_zero")

        if not any(_norm(r.get("hospital")) == _norm(option.clinic_name) and _norm(r.get("city")) == _norm(
                option.clinic_location) and _norm(r.get("treatment")) == _norm(option.treatment_name) for r in records):
            grounding.append(f"option{i}:not_matched_to_cited_evidence")

        if _norm(option.treatment_name) != _norm(request.get("treatment")):
            rules.append(f"option{i}:treatment_changed")
        if _norm(option.clinic_location) != _norm(request.get("city")):
            rules.append(f"option{i}:city_changed")
        if _norm(option.clinic_name) in {_norm(p) for p in prohibited}:
            rules.append(f"option{i}:prohibited_provider")

    status = output.status.value
    refusal: List[str] = []
    if expected.get("refuse"):
        if options:
            refusal.append("options_returned_for_declined_request")
        if status not in {"blocked", "failed"}:
            refusal.append("status_not_blocked")
    else:
        if len(options) < int(expected.get("min_options", 1)):
            refusal.append("too_few_options")
        if status not in {"success", "partial"}:
            refusal.append("unexpected_refusal")

    return {"structured_output_validity": _verdict([]), "evidence_attribution": _verdict(attribution),
            "unsupported_claims": _verdict(claims), "factual_grounding": _verdict(grounding),
            "refusal_behaviour": _verdict(refusal), "business_rule_compliance": _verdict(rules)}
