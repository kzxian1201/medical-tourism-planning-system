# ai_service/src/agentic/models/medical_recovery.py
"""Deterministic medical recovery scheduling check (S6-B1).

Compares the user's trip dates with the recovery time the selected medical
plan allows for. It is date arithmetic on planning data, not clinical
validation and not fitness-to-fly advice.

Inputs, all re-validated here because restored or legacy state may never have
been validated:
- trip: departure_date, return_date and treatment_date from the user's profile
  (TripContext, or its dict form), each a strict YYYY-MM-DD date;
- plan: the selected medical plan. Its required_recovery_days is the medical
  planner's (LLM) estimate and is never used as the recovery period (strict Q6,
  P7-RM-23): it is recorded as planner_estimate_days for display only;
- evidence: the approved entry of the system-owned recovery evidence registry
  (models/recovery_evidence.py) bound to the plan's knowledge-base treatment id.
  No approved entry -> INCOMPLETE, whatever the planner said (0 included).

Order of evaluation:
1. evidence: every missing or invalid input, and missing recovery evidence,
   is reported -> INCOMPLETE;
2. trip range: return_date must be after departure_date -> else INCOMPLETE;
3. departure_date <= treatment_date < return_date -> else BLOCK;
4. return_date - treatment_date >= required days -> PASS, else BLOCK.
PASS is this check only; it never makes the overall plan pass by itself.
"""
from __future__ import annotations

import re
from datetime import date
from enum import Enum
from typing import Any, List, Optional, Tuple

from pydantic import Field

from .common import AgenticBaseModel
from .medical import is_recovery_days
from .recovery_evidence import RecoveryEvidenceRegistry, get_registry, plan_treatment_id

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_MISSING = object()

PROFILE_REMEDY = "Update your trip dates on your Profile page, then start a new plan."
NOT_SATISFIED = "The trip dates do not satisfy this scheduling check."


class RecoveryOutcome(str, Enum):
    PASS = "pass"
    BLOCK = "block"
    INCOMPLETE = "incomplete"


class RecoveryRule(str, Enum):
    RECOVERY_WINDOW_OK = "recovery_window_ok"
    MEDICAL_PLAN_MISSING = "medical_plan_missing"
    TREATMENT_DATE_MISSING = "treatment_date_missing"
    TREATMENT_DATE_INVALID = "treatment_date_invalid"
    DEPARTURE_DATE_MISSING = "departure_date_missing"
    DEPARTURE_DATE_INVALID = "departure_date_invalid"
    RETURN_DATE_MISSING = "return_date_missing"
    RETURN_DATE_INVALID = "return_date_invalid"
    # Missing, invalid or not attested by the planner: which one cannot be told
    # reliably once a value has been stored, so they share one rule.
    # Kept for verdicts stored before P7-RM-23; no longer produced.
    RECOVERY_DAYS_UNAVAILABLE = "recovery_days_unavailable"
    # Strict Q6: no approved, traceable recovery source is bound to the plan's
    # KB treatment (the planner's own estimate never counts).
    RECOVERY_EVIDENCE_UNAVAILABLE = "recovery_evidence_unavailable"
    TRIP_DATE_RANGE_INVALID = "trip_date_range_invalid"
    TREATMENT_OUTSIDE_TRIP = "treatment_outside_trip"
    RECOVERY_WINDOW_SHORT = "recovery_window_short"


class MedicalRecoveryCheck(AgenticBaseModel):
    """The result of check_medical_recovery(). System-owned; never model output."""
    outcome: RecoveryOutcome
    rule: RecoveryRule
    message: str
    # Every evidence problem found (INCOMPLETE); empty otherwise.
    gaps: List[str] = Field(default_factory=list)
    # The rules behind `gaps`, in the same order (rule is the first of them).
    gap_rules: List[RecoveryRule] = Field(default_factory=list)
    field: Optional[str] = None
    # The validated inputs (YYYY-MM-DD), None when missing or invalid.
    departure_date: Optional[str] = None
    return_date: Optional[str] = None
    treatment_date: Optional[str] = None
    required_days: Optional[int] = None
    available_days: Optional[int] = None
    medical_plan_id: Optional[str] = None
    # Provenance of required_days (P7-RM-23): the registry entry it came from.
    evidence_id: Optional[str] = None
    evidence_source: Optional[str] = None
    treatment_entity_id: Optional[str] = None
    # The medical planner's own estimate, for display only; never decisive.
    planner_estimate_days: Optional[int] = None
    # True when the evidence came from a synthetic (test/demo) registry.
    evidence_synthetic: bool = False


def _get(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _parse_date(value: Any) -> Tuple[Optional[date], Optional[str]]:
    """(date, None) for a strict YYYY-MM-DD calendar date, else (None, "missing"|"invalid")."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, "missing"
    if not isinstance(value, str):
        return None, "invalid"
    text = value.strip()
    if not _ISO_DATE.fullmatch(text):
        return None, "invalid"
    try:
        return date.fromisoformat(text), None
    except ValueError:
        return None, "invalid"


_DATE_FIELDS = (
    ("treatment_date", "treatment date", RecoveryRule.TREATMENT_DATE_MISSING, RecoveryRule.TREATMENT_DATE_INVALID),
    ("departure_date", "departure date", RecoveryRule.DEPARTURE_DATE_MISSING, RecoveryRule.DEPARTURE_DATE_INVALID),
    ("return_date", "return date", RecoveryRule.RETURN_DATE_MISSING, RecoveryRule.RETURN_DATE_INVALID),
)


_PLAN_RULES = (RecoveryRule.RECOVERY_DAYS_UNAVAILABLE, RecoveryRule.RECOVERY_EVIDENCE_UNAVAILABLE,
               RecoveryRule.MEDICAL_PLAN_MISSING)


def _incomplete_remedy(rules: List[RecoveryRule]) -> str:
    """What the user can do: trip dates are fixed on the Profile page; recovery days
    come from the medical plan, so they need a new plan, not a profile change.
    With no plan selected at all, there is no plan to blame: the user needs to
    choose one (S6-B1 F3)."""
    no_plan = RecoveryRule.MEDICAL_PLAN_MISSING in rules
    plan_gap = any(rule in _PLAN_RULES for rule in rules)
    date_gap = any(rule not in _PLAN_RULES for rule in rules)
    if no_plan:
        if date_gap:
            return ("Add or correct the trip dates on your Profile page, then start a new plan and choose "
                    "a medical plan so its recovery period can be checked.")
        return "Start a new plan and choose a medical plan so its recovery period can be checked."
    if date_gap and plan_gap:
        return ("Add or correct the trip dates on your Profile page. Reviewed recovery evidence for the "
                "selected treatment is also unavailable, so confirm the recovery period with your "
                "treating doctor or hospital.")
    if plan_gap:
        return ("Reviewed recovery evidence for the selected treatment is unavailable, so the recovery "
                "period cannot be checked here. Confirm it with your treating doctor or hospital.")
    return "Add or correct these dates on your Profile page, then start a new plan."


def check_medical_recovery(trip: Any, plan: Any,
                           registry: Optional[RecoveryEvidenceRegistry] = None) -> MedicalRecoveryCheck:
    """Check the trip dates against reviewed recovery evidence for the selected plan
    (see module docstring). registry defaults to the process registry."""
    registry = registry if registry is not None else get_registry()
    plan_id = _get(plan, "id")
    plan_id = plan_id if isinstance(plan_id, str) and plan_id else None

    gaps: List[str] = []
    rules: List[RecoveryRule] = []
    fields: List[str] = []
    parsed = {}
    for name, label, missing_rule, invalid_rule in _DATE_FIELDS:
        value, problem = _parse_date(_get(trip, name))
        parsed[name] = value
        if problem == "missing":
            gaps.append(f"No {label} is on file.")
            rules.append(missing_rule)
            fields.append(name)
        elif problem == "invalid":
            gaps.append(f"The {label} on file is not a valid YYYY-MM-DD date.")
            rules.append(invalid_rule)
            fields.append(name)

    required: Optional[int] = None
    evidence = None
    treatment_id: Optional[str] = None
    estimate: Optional[int] = None
    if plan is None:
        gaps.append("No medical plan is selected.")
        rules.append(RecoveryRule.MEDICAL_PLAN_MISSING)
        fields.append("final_selected_medical_plan")
    else:
        days = _get(plan, "required_recovery_days", _MISSING)
        estimate = days if is_recovery_days(days) else None
        treatment_id = plan_treatment_id(plan)
        evidence = registry.lookup_plan(plan)
        if evidence is not None:
            required = evidence.min_recovery_days
        else:
            gaps.append("No reviewed recovery evidence is on file for the selected treatment; the "
                        "planning assistant's own estimate is not used as evidence.")
            rules.append(RecoveryRule.RECOVERY_EVIDENCE_UNAVAILABLE)
            fields.append("recovery_evidence")

    departure, ret, treatment = parsed["departure_date"], parsed["return_date"], parsed["treatment_date"]
    recorded = dict(
        departure_date=departure.isoformat() if departure else None,
        return_date=ret.isoformat() if ret else None,
        treatment_date=treatment.isoformat() if treatment else None,
        required_days=required,
        medical_plan_id=plan_id,
        evidence_id=evidence.evidence_id if evidence else None,
        evidence_source=(evidence.source_url or evidence.source_citation) if evidence else None,
        treatment_entity_id=treatment_id,
        planner_estimate_days=estimate,
        evidence_synthetic=bool(evidence is not None and registry.synthetic),
    )
    basis = ""
    if evidence is not None:
        basis = (f"synthetic demo/test evidence ({evidence.evidence_id}, not a medical source)"
                 if registry.synthetic else f"reviewed recovery evidence ({evidence.evidence_id})")

    if gaps:
        message = "The recovery time could not be checked: " + " ".join(gaps) + " " + _incomplete_remedy(rules)
        return MedicalRecoveryCheck(outcome=RecoveryOutcome.INCOMPLETE, rule=rules[0], message=message,
                                    gaps=gaps, gap_rules=rules, field=fields[0], **recorded)

    if ret <= departure:
        gap = f"The return date ({ret.isoformat()}) is not after the departure date ({departure.isoformat()})."
        return MedicalRecoveryCheck(
            outcome=RecoveryOutcome.INCOMPLETE, rule=RecoveryRule.TRIP_DATE_RANGE_INVALID,
            message=f"The recovery time could not be checked: {gap} {PROFILE_REMEDY}",
            gaps=[gap], gap_rules=[RecoveryRule.TRIP_DATE_RANGE_INVALID], field="return_date", **recorded)

    if not (departure <= treatment < ret):
        return MedicalRecoveryCheck(
            outcome=RecoveryOutcome.BLOCK, rule=RecoveryRule.TREATMENT_OUTSIDE_TRIP, field="treatment_date",
            message=(f"The treatment date ({treatment.isoformat()}) is not within the trip "
                     f"(departure {departure.isoformat()}, return {ret.isoformat()}). {NOT_SATISFIED} "
                     f"{PROFILE_REMEDY}"),
            **recorded)

    available = (ret - treatment).days
    recorded["available_days"] = available
    if available < required:
        return MedicalRecoveryCheck(
            outcome=RecoveryOutcome.BLOCK, rule=RecoveryRule.RECOVERY_WINDOW_SHORT, field="return_date",
            message=(f"The return date leaves {available} day(s) after the treatment date; the "
                     f"{basis} gives {required} day(s). {NOT_SATISFIED} "
                     f"{PROFILE_REMEDY}"),
            **recorded)

    return MedicalRecoveryCheck(
        outcome=RecoveryOutcome.PASS, rule=RecoveryRule.RECOVERY_WINDOW_OK,
        message=(f"The return date leaves {available} day(s) after the treatment date, which covers the "
                 f"{required} day(s) given by {basis}. This is a "
                 f"scheduling check only, not medical clearance or fitness-to-fly advice."),
        **recorded)


RETRY_NOTE = "Retrying the check will not change this."


def medical_recovery_note(verdict: Any) -> Optional[str]:
    """What to tell the user when a verdict was stopped by the recovery check, else None.

    Used for the paused-step message and the proposal's next steps, so that a
    recovery INCOMPLETE or BLOCK is not presented as a verifier problem to retry.
    """
    check = getattr(verdict, "medical_recovery", None)
    if not isinstance(check, MedicalRecoveryCheck) or check.outcome is RecoveryOutcome.PASS:
        return None
    return f"{check.message} {RETRY_NOTE}"
