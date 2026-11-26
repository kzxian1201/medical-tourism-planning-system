# ai_service/test/agentic/test_s6b2a_verifier_prompt.py
"""S6-B2-A: the travel verifier's system prompt matches its structured-output schema.

Approved 2026-11-12:
- the prompt describes the real ModelVerdict schema (decision, violations, severity,
  evidence_gaps, confidence, feedback) and all five decisions; no is_valid;
- missing evidence is never assumed valid or passed: it is an evidence gap (INCOMPLETE);
- medical recovery is a deterministic, system-owned check; the LLM does not judge recovery
  or fitness to fly and cannot override it;
- no unfilled placeholders, no reference to a non-existent final auditor;
- the schema itself is unchanged.
Offline only: the model factory and create_agent are stubbed, nothing is called.
"""
import json
import re

import pytest
from langchain.agents.structured_output import _SchemaSpec

from ai_service.src.agentic.agents import verification_agent as va
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.models.profile import TripContext, UserPreferences
from ai_service.src.agentic.models.verification import (
    ModelVerdict, PolicySeverity, PolicyViolation, VerificationDecision, VerificationOutput)

SCHEMA = _SchemaSpec(VerificationOutput).json_schema


@pytest.fixture
def built(monkeypatch):
    """System prompts and response formats exactly as VerificationAgent builds them."""
    calls = []
    monkeypatch.setattr(va, "get_model", lambda role, config: object())
    monkeypatch.setattr(va, "create_agent", lambda **kwargs: calls.append(kwargs) or object())
    agent = va.VerificationAgent(AppConfig.from_env())
    by_scope = {scope: call for scope, call in zip(sorted(agent.VALID_SCOPES), [None] * 3)}
    for call in calls:
        for scope in agent.VALID_SCOPES:
            if call["system_prompt"].endswith(agent._scope_rules(scope)):
                by_scope[scope] = call
    return agent, by_scope


@pytest.fixture
def prompt(built):
    return built[1]["travel"]["system_prompt"]


def _backticked(text):
    return set(re.findall(r"`([^`]+)`", text))


def _section(prompt, heading, next_heading):
    """The text under a prompt heading. Asserts the heading exists first, so a prompt
    without it fails with a clear message rather than an IndexError (R5)."""
    assert heading in prompt, f"prompt has no {heading!r} section"
    return prompt.split(heading, 1)[1].split(next_heading, 1)[0]


# ---------------------------------------------------------------------------
# Schema alignment
# ---------------------------------------------------------------------------

def test_A1_the_travel_agent_uses_the_verification_output_schema(built):
    agent, by_scope = built
    response_format = by_scope["travel"]["response_format"]
    assert response_format.schema is VerificationOutput
    assert by_scope["travel"]["tools"] == []


def test_A2_every_output_name_the_prompt_uses_exists_in_the_schema(prompt):
    known = set(SCHEMA["properties"]) | set(ModelVerdict.model_fields) | set(PolicyViolation.model_fields)
    known |= {d.value for d in VerificationDecision} | {s.value for s in PolicySeverity}
    assert _backticked(prompt) <= known, _backticked(prompt) - known


def test_A3_the_prompt_explains_the_verdict_fields(prompt):
    for name in ("verdict", "decision", "violations", "severity", "evidence_gaps", "confidence", "feedback",
                 "policy", "rule", "message", "field", "retryable", "human_review_required"):
        assert f"`{name}`" in prompt, name


def test_A4_all_five_decisions_and_all_four_severities_are_described(prompt):
    for decision in VerificationDecision:
        assert re.search(rf"- `{decision.value}`: \S", prompt), decision
    for severity in PolicySeverity:
        assert f"`{severity.value}` (" in prompt, severity


def test_A5_no_unsupported_is_valid_output_is_requested(prompt):
    assert "is_valid" not in prompt
    assert "is_valid" not in json.dumps(SCHEMA)                     # never was a schema field


def test_A6_input_fields_named_in_the_prompt_exist_in_the_profile_model(prompt):
    trip = set(TripContext.model_fields)
    for name in re.findall(r"current_trip\.([a-z_]+)", prompt):
        assert name in trip, name
    for name in ("origin_city", "destination_country", "medical_destination_city", "departure_date",
                 "estimated_budget", "num_guests"):
        assert name in prompt and name in trip
    for name in ("accessibility_needs", "preferred_airlines", "travel_class_preference"):
        assert name in prompt and name in UserPreferences.model_fields


# ---------------------------------------------------------------------------
# Missing evidence is never passed
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("phrase", [
    "MUST PASS", "PASS this check automatically", "ASSUME", "assume the dates", "assume location matches",
    "safely coordinated", "may be acceptable",
])
def test_B1_no_instruction_to_pass_or_assume_on_missing_evidence(prompt, phrase):
    assert phrase.lower() not in prompt.lower().replace("never invent, estimate or assume", "")


def test_B2_missing_information_is_an_evidence_gap_and_incomplete(prompt):
    assert "Never use `pass` while any evidence gap remains." in prompt
    assert re.search(r"- `incomplete`: required information is missing", prompt)
    assert "never counts as passed" in prompt
    assert "add an evidence gap that names what is missing and which check it affects" in prompt
    assert "do not combine gaps with `pass`" in prompt
    assert "Never leave an entry empty." in prompt                 # blank gaps are invalid output (E7)
    travel_rules = va.VerificationAgent._scope_rules("travel")
    assert "evidence gap, never a pass" in travel_rules
    assert "empty flight list may be acceptable" not in travel_rules


def test_B3_confidence_never_makes_a_plan_pass(prompt):
    assert "never makes a plan pass" in prompt


# ---------------------------------------------------------------------------
# Recovery is system-owned; no clinical judgement
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("phrase", [
    "fly-safe", "fly safe", "safe to fly", "fit to fly", "enough days booked", "surgery recovery",
    "for the specific medical procedure", "recovery logic", "medically cleared",
])
def test_C1_no_llm_owned_recovery_or_clinical_judgement(prompt, phrase):
    assert phrase not in prompt.lower()


def test_C2_recovery_is_stated_as_system_owned_and_not_overridable(prompt):
    section = _section(prompt, "MEDICAL RECOVERY IS NOT YOUR CHECK", "CHECKS")
    assert "checked by the system itself, deterministically" in section
    assert "Do not assess recovery time, treatment timing, medical suitability or fitness to fly." in section
    assert "Do not raise violations or evidence gaps about recovery or treatment dates." in section
    assert "cannot change or override the system's recovery check" in section
    # The checks the LLM does run never mention recovery or treatment dates.
    checks = _section(prompt, "\nCHECKS\n", "\nOUTPUT\n")
    assert "recovery" not in checks.lower() and "treatment_date" not in checks and "return_date" not in checks


def test_C3_feedback_gives_no_medical_advice(prompt):
    assert "Do not give medical advice." in prompt


# ---------------------------------------------------------------------------
# No placeholders or references to steps that do not exist
# ---------------------------------------------------------------------------

def test_D1_no_unfilled_placeholders(prompt):
    assert "{" not in prompt and "}" not in prompt
    assert "user_profile" not in prompt and "travel_plan" not in prompt


def test_D2_no_reference_to_a_final_auditor(prompt):
    assert "auditor" not in prompt.lower()


def test_D3_the_prompt_says_the_system_makes_the_final_decision(prompt):
    assert "the system decides what to accept from your verdict" in prompt
    assert "Leave `message` and `error` empty; they are not used." in prompt


def test_D4_the_prompt_describes_the_input_the_verifier_actually_receives(prompt):
    # verify_plan sends "User Profile:" and "Plan Data:" with "flight" and "hotel" (verification_agent.py).
    assert '"User Profile"' in prompt and '"Plan Data"' in prompt
    assert '"flight"' in prompt and '"hotel"' in prompt


# ---------------------------------------------------------------------------
# Unchanged: the schema, the other scopes, the prompt assembly
# ---------------------------------------------------------------------------

def test_E1_structured_output_schema_is_unchanged():
    assert list(SCHEMA["properties"]) == ["verdict", "message", "error"] and SCHEMA["required"] == ["verdict"]
    mv = SCHEMA["$defs"]["ModelVerdict"]
    assert list(mv["properties"]) == ["decision", "violations", "evidence_gaps", "confidence", "feedback"]
    assert mv["required"] == ["decision"]
    pv = SCHEMA["$defs"]["PolicyViolation"]
    assert list(pv["properties"]) == ["policy", "rule", "severity", "message", "field", "retryable",
                                      "human_review_required", "metadata"]
    assert pv["required"] == ["policy", "rule", "severity", "message"]
    assert SCHEMA["$defs"]["VerificationDecision"]["enum"] == ["pass", "revise", "block", "human_review", "incomplete"]
    assert SCHEMA["$defs"]["PolicySeverity"]["enum"] == ["info", "warning", "error", "critical"]
    for system_owned in ("accepted_decision", "proposed_decision", "reason_category", "triggered_rules",
                         "verified_flight_id", "verified_accommodation_id", "medical_recovery"):
        assert system_owned not in json.dumps(SCHEMA)


def test_E2_other_scopes_keep_their_rules_and_share_the_same_base_prompt(built):
    agent, by_scope = built
    assert set(by_scope) == {"medical", "travel", "logistics"} and all(by_scope.values())
    base = agent.base_template
    for scope, call in by_scope.items():
        assert call["system_prompt"] == f"{base}\n\n{agent._scope_rules(scope)}"
    assert agent._scope_rules("medical").startswith("Medical verification:\n1. Verify that clinic_location exists.")
    assert agent._scope_rules("logistics").startswith("Logistics verification:\n1. Verify that local transportation")


# ---------------------------------------------------------------------------
# B2-A amendment (approved 2026-11-12): R1 location, R2 budget, R3 accessibility,
# R4 airport codes. Facts the prompt states about the system are checked against code.
# ---------------------------------------------------------------------------

from ai_service.src.agentic.graph.subgraphs.medical_subgraph import budget_ceiling      # noqa: E402
from ai_service.src.agentic.models.travel import AccommodationOption, FlightOptionSummary  # noqa: E402


@pytest.fixture
def checks(prompt):
    return _section(prompt, "\nCHECKS\n", "\nOUTPUT\n")


def _item(checks, number, label):
    start = checks.index(f"{number}. {label}")
    nxt = checks.find(f"\n{number + 1}. ", start)
    end = checks.find("\n\nApart from", start) if nxt == -1 else nxt
    return checks[start:end]


def test_R1_location_stays_strict_and_never_guesses_the_hospital(checks):
    location = _item(checks, 1, "Location (required).")
    assert "current_trip.destination_country" in location and "current_trip.medical_destination_city" in location
    assert "Do not guess or infer where the hospital is." in location
    assert "If the destination is not stated, or the match cannot be established from the data, record an evidence gap." in location
    assert "skip" not in location.lower()


def test_R2_a_missing_optional_budget_skips_the_check_without_a_gap(checks):
    budget = _item(checks, 3, "Budget (only when the user gave a budget).")
    assert "If current_trip.estimated_budget is empty or missing, skip this check." in budget
    assert "A missing budget is not an evidence gap." in budget


def test_R2_hotel_cost_is_the_explicit_total_never_derived_from_nightly_rates(checks):
    budget = _item(checks, 3, "Budget")
    assert "Hotel cost: the hotel's total_cost_estimate." in budget
    assert "Do not work out a hotel total from cost_per_night: the number of nights is not verified." in budget
    assert "Flight cost: the flight's total_cost." in budget
    for name in ("total_cost_estimate", "cost_per_night"):
        assert name in AccommodationOption.model_fields
    assert "total_cost" in FlightOptionSummary.model_fields


def test_R2_missing_or_ambiguous_costs_are_never_zero_and_are_a_budget_gap(checks):
    budget = _item(checks, 3, "Budget")
    assert "Never treat a missing cost as zero." in budget
    assert "If a cost or a currency the comparison needs cannot be established, record an evidence gap for the budget check." in budget


def test_R2_amounts_in_different_currencies_are_not_compared_or_converted(checks, prompt):
    budget = _item(checks, 3, "Budget")
    assert "Compare only amounts in the same currency. Do not convert currencies." in budget
    assert "convert" not in prompt.lower().replace("do not convert currencies", "")
    # The stated currency convention for budgets is the system's own (budget_ceiling).
    assert "A budget given as a plain number is in USD; a budget that states its own currency is in that currency." in budget
    assert budget_ceiling(5000)[1] == "USD" and budget_ceiling("5000")[1] == "USD"
    assert budget_ceiling({"amount": 5000, "currency": "myr"})[1] == "MYR"


def test_R3_unavailable_accessibility_attributes_are_not_evidence_gaps(checks):
    needs = _item(checks, 4, "Stated needs")
    assert "Check a need only against attributes present in the data, for example the hotel's accessibility_features." in needs
    assert "The flight data has no accessibility attributes; that alone is not an evidence gap." in needs
    assert "accessibility_features" in AccommodationOption.model_fields
    assert not any("access" in name for name in FlightOptionSummary.model_fields)   # the stated fact holds


def test_R3_unavailable_information_is_distinguished_from_a_mismatch(checks):
    needs = _item(checks, 4, "Stated needs")
    assert "Never say a need is met when the data does not show it." in needs
    assert "If the data contradicts a need, report a violation." in needs
    assert "If the data simply does not show whether a need is met, that is neither a violation nor an evidence gap" in needs


def test_R4_airport_codes_are_not_resolved_from_general_knowledge(checks, built):
    assert "Use only evidence stated in the input." in checks
    assert ("Do not rely on your own knowledge of which city or country an airport code belongs to: "
            "if a check can only be decided that way, record an evidence gap.") in checks
    assert "as established from the data" in va.VerificationAgent._scope_rules("travel")


def test_R_the_only_exceptions_to_the_evidence_gap_rule_are_the_stated_ones(checks):
    tail = checks[checks.index("Apart from the cases above"):]
    assert tail.startswith("Apart from the cases above that say otherwise (a missing budget, attributes the input does not carry)")
    assert "never counts as passed" in tail


# ---------------------------------------------------------------------------
# Final B2-A amendment (approved 2026-11-12): budget completeness and currency,
# unconfirmed stated needs.
# ---------------------------------------------------------------------------

def _budget(checks):
    return _item(checks, 3, "Budget (only when the user gave a budget).")


def _needs(checks):
    return _item(checks, 4, "Stated needs")


def test_F1_a_currency_mismatch_is_a_budget_evidence_gap(checks):
    budget = _budget(checks)
    assert ("If the flight cost, the hotel cost and the budget are not all in the same currency, "
            "the comparison cannot be made: record an evidence gap for the budget check.") in budget
    assert "Do not convert currencies." in budget


def test_F2_the_budget_check_is_satisfied_only_with_both_costs_one_currency_and_within_budget(checks):
    budget = _budget(checks)
    assert ("The budget check is satisfied only when both costs are established, all three amounts are in the "
            "same established currency, and the flight cost plus the hotel cost does not exceed the budget.") in budget
    assert "If the sum exceeds the budget, report it." in budget
    assert "clearly exceeds" not in budget                       # no tolerance wording left


def test_F2b_missing_costs_and_missing_or_ambiguous_currencies_are_budget_gaps(checks):
    budget = _budget(checks)
    assert ("This includes a missing flight cost or hotel cost, and a missing or ambiguous currency on either cost."
            in budget)
    assert "Never treat a missing cost as zero." in budget
    assert "Do not work out a hotel total from cost_per_night: the number of nights is not verified." in budget


def test_F2c_a_cost_never_takes_its_currency_from_the_budget(checks):
    budget = _budget(checks)
    assert "This applies to the budget only: never take a cost's currency from the budget's currency." in budget


def test_F3_a_missing_budget_remains_optional(checks):
    budget = _budget(checks)
    assert budget.startswith("3. Budget (only when the user gave a budget).")
    assert "If current_trip.estimated_budget is empty or missing, skip this check. A missing budget is not an evidence gap." in budget
    assert "(a missing budget, attributes the input does not carry)" in checks


def test_F4_an_unconfirmed_need_is_no_violation_no_gap_and_does_not_by_itself_prevent_pass(checks):
    needs = _needs(checks)
    assert ("If the data simply does not show whether a need is met, that is neither a violation nor an evidence gap "
            "and does not by itself prevent `pass`") in needs
    assert "If the data contradicts a need, report a violation." in needs           # a confirmed mismatch
    assert "Never say a need is met when the data does not show it." in needs


def test_F5_feedback_names_every_unconfirmed_need_and_never_claims_everything_was_verified(checks):
    needs = _needs(checks)
    assert "`feedback` must then name each need that could not be confirmed" in needs
    assert "must not say that all of the user's requirements were verified" in needs


def test_F6_recovery_ownership_and_schema_alignment_unchanged(prompt):
    section = _section(prompt, "MEDICAL RECOVERY IS NOT YOUR CHECK", "CHECKS")
    assert "cannot change or override the system's recovery check" in section
    known = set(SCHEMA["properties"]) | set(ModelVerdict.model_fields) | set(PolicyViolation.model_fields)
    known |= {d.value for d in VerificationDecision} | {s.value for s in PolicySeverity}
    assert _backticked(prompt) <= known
    assert "{" not in prompt and "}" not in prompt
