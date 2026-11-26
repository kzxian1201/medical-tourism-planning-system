# ai_service/test/agentic/test_p01_s3_acceptance.py
"""P0-1 S3: focused tests for parts of acceptance the A/B/C/D/M groups do not pin down.

Approved 2026-11-11:
- E6 + addition: a system-made INCOMPLETE with reason_category=not_verified always
  records TriggeredRule.NOT_VERIFIED; both fields are system-owned.
- R-2 (E1): a verifier handing back a VerificationVerdict that already carries
  acceptance values cannot override what the system accepts.
- E7: an empty or whitespace-only evidence gap is invalid output: INCOMPLETE with
  reason invalid_output, the entry kept (not silently dropped), never a PASS.
  Enforced by the acceptance step, not by the prompt.
"""
import pytest

from ai_service.src.agentic.graph.graph import route_after_travel
from ai_service.src.agentic.graph.subgraphs.logistics_subgraph import check_travel_verified
from ai_service.src.agentic.graph.subgraphs.travel_subgraph import _run_verify_travel
from ai_service.src.agentic.models.verification import (
    ReasonCategory,
    TriggeredRule,
    VerificationDecision,
    VerificationOutput,
    VerificationVerdict,
    accept_verdict,
    is_pass_for,
    system_incomplete,
)

from p01_support import (
    BLOCK, CRITICAL, ERROR, HUMAN_REVIEW, INCOMPLETE, PASS, REVISE, WARNING, ScriptedVerifier, model_output,
    model_verdict, plain, system_verdict, dated_travel_state,
    travel_state, violation,
)
from ai_service.src.agentic.models.verification import PolicySeverity
from test_p01_model_verdict import parse_like_the_verifier_agent

INFO = PolicySeverity.INFO

SYSTEM_REASONS = [ReasonCategory.VERIFIER_EXCEPTION, ReasonCategory.VERIFIER_TIMEOUT, ReasonCategory.INVALID_OUTPUT,
                  ReasonCategory.MISSING_SELECTION, ReasonCategory.NOT_VERIFIED]


async def _verify(output):
    state = dated_travel_state()
    command = await _run_verify_travel(state, ScriptedVerifier(output))
    after = {**state, **command.update}
    return after, after["travel_verification"]


# ---------------------------------------------------------------------------
# not_verified always comes with its rule
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("reason", SYSTEM_REASONS, ids=lambda r: r.value)
def test_S3_system_incomplete_records_the_rule_named_after_its_reason(reason):
    verdict = system_incomplete(reason, "why")
    assert verdict.decision is VerificationDecision.INCOMPLETE
    assert verdict.accepted_decision is VerificationDecision.INCOMPLETE
    assert verdict.proposed_decision is None                  # the model proposed nothing usable
    assert verdict.reason_category is reason
    assert verdict.triggered_rules == [TriggeredRule(reason.value)]


def test_S3_logistics_entry_stop_is_not_verified_with_its_rule():
    state = dated_travel_state(verdict=system_verdict(decision=PASS))         # old PASS, no accepted_decision
    command = check_travel_verified(state)
    stored = command.update["travel_verification"]

    assert command.goto != "planner"
    assert stored.reason_category is ReasonCategory.NOT_VERIFIED
    assert stored.triggered_rules == [TriggeredRule.NOT_VERIFIED]
    assert stored.decision is stored.accepted_decision is VerificationDecision.INCOMPLETE


@pytest.mark.asyncio
async def test_S3_the_model_cannot_claim_not_verified():
    # Sent by the model, both names are dropped; a clean PASS is accepted as such.
    output = model_output(PASS, reason_category="not_verified", triggered_rules=["not_verified"])
    _, stored = await _verify(output)
    assert stored.reason_category is ReasonCategory.ACCEPTED
    assert TriggeredRule.NOT_VERIFIED not in stored.triggered_rules


# ---------------------------------------------------------------------------
# R-2: a pre-filled VerificationVerdict cannot override acceptance
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_S3_R2_prefilled_acceptance_values_on_the_verdict_are_recomputed():
    prefilled = VerificationVerdict(
        decision=PASS, violations=[violation(CRITICAL)], feedback="looks fine",
        proposed_decision=PASS, accepted_decision=PASS, reason_category=ReasonCategory.ACCEPTED, triggered_rules=[],
        verified_flight_id="fl-1", verified_accommodation_id="h-1")
    after, stored = await _verify(VerificationOutput(verdict=prefilled))

    assert stored.accepted_decision is VerificationDecision.BLOCK
    assert stored.decision is VerificationDecision.BLOCK
    assert stored.reason_category is ReasonCategory.CRITICAL_VIOLATION
    assert TriggeredRule.CRITICAL_VIOLATION in stored.triggered_rules
    assert not is_pass_for(stored, after["final_selected_flight"], after["final_selected_accommodation"])
    assert route_after_travel(after) == "close_early"


def test_S3_accept_verdict_reads_only_model_owned_fields_and_sets_no_pair():
    prefilled = VerificationVerdict(decision=REVISE, accepted_decision=PASS, reason_category=ReasonCategory.ACCEPTED,
                                    triggered_rules=[TriggeredRule.WARNING], verified_flight_id="fl-1",
                                    verified_accommodation_id="h-1")
    accepted = accept_verdict(prefilled)
    assert (plain(accepted.proposed_decision), plain(accepted.accepted_decision)) == ("revise", "revise")
    assert accepted.reason_category is ReasonCategory.MODEL_REVISE
    assert accepted.triggered_rules == [TriggeredRule.MODEL_REVISE]
    assert (accepted.verified_flight_id, accepted.verified_accommodation_id) == (None, None)   # caller stamps the pair


# ---------------------------------------------------------------------------
# E7: empty or whitespace-only evidence gaps (F1, F2)
# - Malformed output wins over every proposed decision, BLOCK included:
#   INCOMPLETE / invalid_output. "A model BLOCK is never lowered" is a rule of
#   the normal matrix, not of malformed-output handling (approved 2026-11-11).
# - Every rule that fired on the content is recorded with invalid_output;
#   evidence_gap only when at least one gap is meaningful.
# - Violations and gaps are stored exactly as given (no stripping, no filtering).
# ---------------------------------------------------------------------------

T = TriggeredRule
EMPTY_GAP_CASES = {
    # id: (model decision, violations, gaps, exact triggered_rules)
    "pass_empty": (PASS, [], [""], {T.INVALID_OUTPUT}),
    "pass_whitespace": (PASS, [], ["   "], {T.INVALID_OUTPUT}),
    "pass_conflict_and_tab": (PASS, [], ["  conflict: the clinic and the itinerary give different dates  ", "\t"],
                              {T.EVIDENCE_GAP, T.INVALID_OUTPUT}),
    "pass_info_hr_newline": (PASS, [(INFO, True)], ["\n"], {T.INVALID_OUTPUT}),        # INFO fires no rule
    "pass_error_hr_warning_blank": (PASS, [(ERROR, True), (WARNING, False)], [" "],
                                    {T.ERROR_VIOLATION, T.WARNING, T.HUMAN_REVIEW_REQUIRED, T.INVALID_OUTPUT}),
    "revise_blank": (REVISE, [], [" "], {T.MODEL_REVISE, T.INVALID_OUTPUT}),
    "human_review_critical_hr_blank": (HUMAN_REVIEW, [(CRITICAL, True)], ["  "],
                                       {T.MODEL_HUMAN_REVIEW, T.CRITICAL_VIOLATION, T.HUMAN_REVIEW_REQUIRED,
                                        T.INVALID_OUTPUT}),
    "incomplete_blank": (INCOMPLETE, [], [""], {T.MODEL_INCOMPLETE, T.INVALID_OUTPUT}),
    "block_blank": (BLOCK, [], [""], {T.MODEL_BLOCK, T.INVALID_OUTPUT}),
    "block_critical_blank": (BLOCK, [(CRITICAL, False)], [""],
                             {T.MODEL_BLOCK, T.CRITICAL_VIOLATION, T.INVALID_OUTPUT}),
    "block_critical_error_warning_meaningful_and_blank": (
        BLOCK, [(CRITICAL, False), (ERROR, False), (WARNING, False)], ["no road distance to the clinic", " \t "],
        {T.MODEL_BLOCK, T.CRITICAL_VIOLATION, T.ERROR_VIOLATION, T.WARNING, T.EVIDENCE_GAP, T.INVALID_OUTPUT}),
}


@pytest.mark.parametrize("case", list(EMPTY_GAP_CASES))
@pytest.mark.asyncio
async def test_S3_blank_evidence_gap_is_invalid_output_and_kept(case):
    decision, kinds, gaps, rules = EMPTY_GAP_CASES[case]
    violations = [violation(severity, human_review_required=hr, rule=f"r{i}") for i, (severity, hr) in enumerate(kinds)]
    after, stored = await _verify(model_output(decision, violations=violations, gaps=gaps))

    assert stored.accepted_decision is VerificationDecision.INCOMPLETE
    assert stored.decision is VerificationDecision.INCOMPLETE
    assert stored.reason_category is ReasonCategory.INVALID_OUTPUT
    assert set(stored.triggered_rules) == rules                          # exactly these, nothing else
    assert plain(stored.proposed_decision) == plain(decision)          # what the model said is kept
    assert stored.evidence_gaps == gaps                                  # exactly as supplied (F1)
    assert [v.model_dump() for v in stored.violations] == [v.model_dump() for v in violations]
    assert route_after_travel(after) == "close_early"
    assert not is_pass_for(stored, after["final_selected_flight"], after["final_selected_accommodation"])


def test_S3_F1_gaps_survive_the_real_parse_path_exactly():
    # The parse the real VerificationAgent uses (ProviderStrategy on VerificationOutput).
    gaps = ["", "   ", "\t", "  conflict: two surgery dates  ", "plain gap"]
    output = parse_like_the_verifier_agent({"verdict": {"decision": "pass", "evidence_gaps": gaps,
                                                        "feedback": "  spaced feedback  "}})
    assert output.verdict.evidence_gaps == gaps
    assert output.verdict.feedback == "spaced feedback"            # the shared stripping still applies elsewhere
    assert accept_verdict(output.verdict).evidence_gaps == gaps


def test_S3_F1_model_schema_for_evidence_gaps_is_unchanged():
    # The structured-output schema still offers a plain list of strings.
    schema = VerificationOutput.model_json_schema()
    gap_schema = schema["$defs"]["ModelVerdict"]["properties"]["evidence_gaps"]
    assert gap_schema["type"] == "array" and gap_schema["items"] == {"type": "string"}


def test_S3_control_meaningful_conflict_gap_is_not_invalid_output():
    accepted = accept_verdict(model_verdict(PASS, gaps=["conflict: two different surgery dates"]))
    assert accepted.accepted_decision is VerificationDecision.INCOMPLETE
    assert accepted.reason_category is ReasonCategory.EVIDENCE_GAP
    assert accepted.evidence_gaps == ["conflict: two different surgery dates"]
