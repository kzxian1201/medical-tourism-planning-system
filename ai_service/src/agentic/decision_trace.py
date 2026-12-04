# ai_service/src/agentic/decision_trace.py
"""Decision trace for run reports (WS-E).

The run report (callbacks.py) says what ran and how long it took. This adds
*why* the run ended where it did: the gate outcomes the system decided, read
from the graph state after the run. Only codes, enum values, counts and opaque
ids are recorded; no prompts, model text, treatment or clinic names, dates or
other health details (same rule as callbacks.py).
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Mapping, Optional


def _get(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _plain(value: Any) -> Any:
    return value.value if isinstance(value, Enum) else value


def _workflow(values: Mapping[str, Any]) -> Dict[str, Any]:
    wf = values.get("workflow")
    errors = _get(wf, "errors", None) or []
    last = errors[-1] if errors else None
    details = _get(last, "details", None) or {}
    return {
        "status": _plain(_get(wf, "status")),
        "stage": _plain(_get(wf, "stage")),
        "errors": len(errors),
        "last_error_code": details.get("code") if isinstance(details, Mapping) else None,
        "last_error_stage": _plain(_get(last, "stage")),
    }


def _recovery(verdict: Any) -> Optional[Dict[str, Any]]:
    check = _get(verdict, "medical_recovery")
    if check is None:
        return None
    return {
        "outcome": _plain(_get(check, "outcome")),
        "rule": _plain(_get(check, "rule")),
        "gap_rules": [_plain(r) for r in (_get(check, "gap_rules") or [])],
        "evidence_id": _get(check, "evidence_id"),
        "evidence_synthetic": bool(_get(check, "evidence_synthetic", False)),
        "planner_estimate_present": _get(check, "planner_estimate_days") is not None,
    }


def _medical(values: Mapping[str, Any]) -> Dict[str, Any]:
    options = values.get("medical_plan_options") or []
    kb_hospital = sum(1 for o in options if _get(_get(_get(o, "catalogue_match"), "hospital"), "entity_id"))
    kb_treatment = sum(1 for o in options if _get(_get(_get(o, "catalogue_match"), "treatment"), "entity_id"))
    with_evidence_ids = sum(1 for o in options if _get(o, "supporting_evidence_ids"))
    selected = values.get("final_selected_medical_plan")
    # Position, not the id: plan ids are written by the model and may carry a
    # treatment or clinic name (review fix: no health details in reports).
    position = next((i for i, o in enumerate(options, start=1) if selected is not None and o == selected), None)
    return {
        "options": len(options),
        # Grounding: how many options the system matched to a KB entry
        # (system-owned catalogue_match, never the model's own provenance).
        "kb_matched_hospital": kb_hospital,
        "kb_matched_treatment": kb_treatment,
        "options_citing_evidence_ids": with_evidence_ids,
        "selected_plan_position": position,
    }


def _verdict(verdict: Any) -> Optional[Dict[str, Any]]:
    if verdict is None:
        return None
    return {
        "proposed": _plain(_get(verdict, "proposed_decision")),
        "accepted": _plain(_get(verdict, "accepted_decision")),
        "reason_category": _plain(_get(verdict, "reason_category")),
        "verified_flight_id": _get(verdict, "verified_flight_id"),
        "verified_accommodation_id": _get(verdict, "verified_accommodation_id"),
    }


def _proposal(values: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    proposal = values.get("final_proposal")
    if proposal is None:
        return None
    financial = _get(proposal, "financial_summary") or values.get("financial_summary")
    return {
        "status": _plain(_get(proposal, "status")),
        "verification_passed": _get(proposal, "verification_passed"),
        "human_approval_required": _get(proposal, "human_approval_required"),
        "budget_status": _plain(_get(financial, "budget_status")),
        "within_budget": _get(financial, "within_budget"),
        "missing_components": [_plain(c) for c in (_get(financial, "missing_components") or [])],
    }


def _safety(values: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    """AG-11: the clinical-boundary decision recorded by the input guard, if any (rule ids, never text)."""
    wf = values.get("workflow")
    for error in reversed(_get(wf, "errors", None) or []):
        details = _get(error, "details", None) or {}
        if isinstance(details, Mapping) and details.get("policy") == "clinical_boundary":
            return {k: details.get(k) for k in ("policy", "policy_version", "decision", "code", "rules",
                                                "logistics_part_detected", "deterministic", "model_called")}
    return None


def _planner_candidates() -> list:
    from .config import ModelConfig
    models = ModelConfig.from_env()
    return [("google", models.planner_primary), *[("google", m) for m in models.planner_fallbacks]]


def _retry_detail(retry: Mapping[str, Any]) -> Dict[str, Any]:
    """Per operation (medical, logistics): attempts, failure codes, and what the fallback policy decided."""
    if not retry:
        return {}
    from .graph.fallback_policy import trace_for
    from .models.retry import RetryRecord
    try:
        ledger = {step: RetryRecord.model_validate(rec) for step, rec in retry.items()}
        # Every ledger operation today is a department planner.
        return trace_for(ledger, roles={}, candidates_by_role={"planner": _planner_candidates()})
    except Exception:  # a trace must never break the request
        return {"error": "retry_detail_unavailable"}


def decision_trace(values: Mapping[str, Any], next_nodes: Any = ()) -> Dict[str, Any]:
    """The system decisions in a graph state snapshot (values) and its pending nodes."""
    travel = values.get("travel_verification")
    retry = values.get("retry_ledger") or {}
    return {
        "paused_before": list(next_nodes or ()),
        "workflow": _workflow(values),
        "medical": _medical(values),
        "travel_verification": _verdict(travel),
        "recovery": _recovery(travel),
        "currency_evidence_records": len(values.get("currency_evidence") or {}),
        "retries": {step: _plain(_get(rec, "outcome")) for step, rec in retry.items()},
        # Sprint 2026-12-03: attempts, failure reasons/categories and the fallback policy's decision per
        # operation (codes only). "retries" above keeps its old shape for existing readers.
        "retry_detail": _retry_detail(retry),
        "proposal": _proposal(values),
        "safety": _safety(values),
    }
