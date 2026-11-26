# ai_service/test/agentic/test_p01_verdict_acceptance.py
"""P0-1 (groups A and B): the system, not the model, decides whether a PASS is accepted.

Written before the fix. The model's output is a proposal; the stored
VerificationVerdict must record the proposed decision, the accepted decision,
why (reason_category) and every rule that fired (triggered_rules), and keep
every violation and evidence gap, whatever the final decision is.

Confirmed rules (project owner, 2026-11-08):
- CRITICAL -> BLOCK; ERROR -> REVISE; ERROR with human_review_required -> HUMAN_REVIEW;
  WARNING keeps the model's decision and is recorded.
- CRITICAL together with a human-review condition -> BLOCK, all reasons kept.
- A PASS with evidence gaps is INCOMPLETE (EVIDENCE_GAP). Gaps are kept even when the
  final decision is REVISE, HUMAN_REVIEW or BLOCK.
- The system may make the model's decision stricter, never more lenient.
- Confidence is recorded only: missing is None (not 1.0), no threshold, never a reason to pass.
- Exceptions, timeouts and invalid output are INCOMPLETE and never a pass.

Approved 2026-11-11:
- Q2: VERIFIER_TIMEOUT_SECONDS (default 60) bounds the whole verifier call,
  SDK transport retries included.
- Q3: reason_category and triggered_rules are set by the system only.
- Q5: conflicting evidence is an evidence gap starting with "conflict:"; never a PASS.
- Q6: SDK-level transport retries (429/5xx) only, inside that timeout; malformed
  model output is never retried.
- Q7: tests of behaviour not implemented yet are strict xfail; controls are ordinary.

The model's own INCOMPLETE (with and without gaps) is covered by
test_p01_multi_violation.py (N24a, N24b), where its reason is defined.

Group A drives `_run_verify_travel` (the production verifier step) with a
scripted model output and checks what is stored. A2 checks the effect on the
route after travel, which does not depend on the new field names.
"""
import asyncio
import time
from dataclasses import dataclass, field as dc_field
from typing import Any, List, Optional, Set

import pytest

from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.graph import graph as graph_module
from ai_service.src.agentic.graph.checkpointing import memory_checkpointer
from ai_service.src.agentic.graph.graph import route_after_travel
from ai_service.src.agentic.graph.subgraphs import travel_subgraph
from ai_service.src.agentic.graph.subgraphs.travel_subgraph import _run_verify_travel
from ai_service.src.agentic.graph.workflow_state import status_of
from ai_service.src.agentic.models.common import WorkflowStatus
from ai_service.src.agentic.models.verification import (
    VerificationOutput,
    VerificationVerdict,
    is_pass_for,
)

from p01_support import (
    BLOCK, CONFLICT_PREFIX, CRITICAL, ERROR, HUMAN_REVIEW, INCOMPLETE, MISSING, PASS, REVISE, SYSTEM_FIELDS,
    VERIFIER_TIMEOUT_ENV, WARNING,
    R_ACCEPTED, R_CRITICAL, R_ERROR, R_EVIDENCE_GAP, R_EXCEPTION, R_HUMAN_REVIEW_REQUIRED, R_INVALID_OUTPUT,
    R_MISSING_SELECTION, R_MODEL_BLOCK, R_MODEL_HUMAN_REVIEW, R_MODEL_REVISE, R_TIMEOUT,
    T_CRITICAL, T_ERROR, T_EVIDENCE_GAP, T_EXCEPTION, T_HUMAN_REVIEW_REQUIRED, T_INVALID_OUTPUT,
    T_MISSING_SELECTION, T_MODEL_BLOCK, T_MODEL_HUMAN_REVIEW, T_MODEL_REVISE, T_TIMEOUT,
    T_WARNING,
    ScriptedVerifier, contract_view, field, model_output, plain, dated_travel_state,
    travel_state, violation,
)
from test_graph_flow import CONFIG, agents, start, start_dated  # noqa: F401  (fixture)

GAPS = ["no road distance between hotel and clinic", "return date not given"]
CONFLICT = f"{CONFLICT_PREFIX} the clinic lists the operation on 3 Dec; the flight lands on 5 Dec"   # Q5


@dataclass
class Case:
    id: str
    decision: Any
    accepted: Any
    rules: Set[str]
    reason: Any
    violations: List[Any] = dc_field(default_factory=list)
    gaps: List[str] = dc_field(default_factory=list)
    confidence: Any = MISSING
    expected_confidence: Any = MISSING     # MISSING = not checked in this case


A_CASES = [
    Case("pass_clean", PASS, PASS, set(), R_ACCEPTED),
    Case("pass_warning", PASS, PASS, {T_WARNING}, R_ACCEPTED, violations=[violation(WARNING)]),
    Case("revise_warning", REVISE, REVISE, {T_MODEL_REVISE, T_WARNING}, R_MODEL_REVISE, violations=[violation(WARNING)]),
    Case("block_warning", BLOCK, BLOCK, {T_MODEL_BLOCK, T_WARNING}, R_MODEL_BLOCK, violations=[violation(WARNING)]),
    Case("human_review", HUMAN_REVIEW, HUMAN_REVIEW, {T_MODEL_HUMAN_REVIEW}, R_MODEL_HUMAN_REVIEW),
    Case("pass_error", PASS, REVISE, {T_ERROR}, R_ERROR, violations=[violation(ERROR)]),
    Case("pass_error_human_review", PASS, HUMAN_REVIEW, {T_ERROR, T_HUMAN_REVIEW_REQUIRED}, R_HUMAN_REVIEW_REQUIRED,
         violations=[violation(ERROR, human_review_required=True)]),
    Case("pass_critical", PASS, BLOCK, {T_CRITICAL}, R_CRITICAL, violations=[violation(CRITICAL)]),
    Case("revise_critical", REVISE, BLOCK, {T_MODEL_REVISE, T_CRITICAL}, R_CRITICAL, violations=[violation(CRITICAL)]),
    Case("critical_with_human_review", PASS, BLOCK, {T_CRITICAL, T_HUMAN_REVIEW_REQUIRED}, R_CRITICAL,
         violations=[violation(CRITICAL, human_review_required=True)]),
    Case("pass_gaps", PASS, INCOMPLETE, {T_EVIDENCE_GAP}, R_EVIDENCE_GAP, gaps=GAPS),
    Case("pass_warning_gaps", PASS, INCOMPLETE, {T_WARNING, T_EVIDENCE_GAP}, R_EVIDENCE_GAP,
         violations=[violation(WARNING)], gaps=GAPS),
    Case("revise_gaps", REVISE, REVISE, {T_MODEL_REVISE, T_EVIDENCE_GAP}, R_MODEL_REVISE, gaps=GAPS),
    Case("human_review_gaps", HUMAN_REVIEW, HUMAN_REVIEW, {T_MODEL_HUMAN_REVIEW, T_EVIDENCE_GAP}, R_MODEL_HUMAN_REVIEW,
         gaps=GAPS),
    Case("block_gaps", BLOCK, BLOCK, {T_MODEL_BLOCK, T_EVIDENCE_GAP}, R_MODEL_BLOCK, gaps=GAPS),
    # Q5: a conflict is an evidence gap (kept verbatim, prefix included), so it follows the gap rules.
    Case("pass_conflict", PASS, INCOMPLETE, {T_EVIDENCE_GAP}, R_EVIDENCE_GAP, gaps=[CONFLICT]),
    Case("pass_critical_conflict", PASS, HUMAN_REVIEW, {T_CRITICAL, T_EVIDENCE_GAP}, R_EVIDENCE_GAP,
         violations=[violation(CRITICAL)], gaps=[CONFLICT]),
    Case("confidence_missing", PASS, PASS, set(), R_ACCEPTED, expected_confidence=None),
    Case("confidence_zero", PASS, PASS, set(), R_ACCEPTED, confidence=0.0, expected_confidence=0.0),
    Case("confidence_high_block", BLOCK, BLOCK, {T_MODEL_BLOCK}, R_MODEL_BLOCK, confidence=1.0, expected_confidence=1.0),
    Case("confidence_high_gaps", PASS, INCOMPLETE, {T_EVIDENCE_GAP}, R_EVIDENCE_GAP, gaps=GAPS,
         confidence=1.0, expected_confidence=1.0),
]


async def verify(output: Any = None, **verifier_kw) -> tuple:
    state = dated_travel_state()
    verifier = ScriptedVerifier(output, **verifier_kw)
    command = await _run_verify_travel(state, verifier)
    return state, command, verifier


# ---------------------------------------------------------------------------
# A1: what is stored for each model output
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("case", A_CASES, ids=lambda c: c.id)
@pytest.mark.asyncio
async def test_A1_stored_verdict_records_proposal_acceptance_and_every_reason(case):
    output = model_output(case.decision, violations=case.violations, gaps=case.gaps, confidence=case.confidence)
    _, command, _ = await verify(output)
    stored = command.update["travel_verification"]

    expected = {
        "proposed_decision": plain(case.decision),
        "accepted_decision": plain(case.accepted),
        "violations": [v.model_dump() for v in case.violations],
        "evidence_gaps": list(case.gaps),
        "triggered_rules": case.rules,
        "reason_category": case.reason,
    }
    actual = contract_view(stored)
    assert actual == expected, f"stored today: decision={plain(field(stored, 'decision'))}"

    if case.expected_confidence is not MISSING:
        assert field(stored, "confidence") == case.expected_confidence


# ---------------------------------------------------------------------------
# A2: the effect on the run (independent of the new field names)
# ---------------------------------------------------------------------------

A2_CASES = [
    # id, model output, route expected, workflow status expected
    ("pass_critical", lambda: model_output(PASS, violations=[violation(CRITICAL)]), "close_early", WorkflowStatus.ERROR),
    ("critical_with_human_review", lambda: model_output(PASS, violations=[violation(CRITICAL, human_review_required=True)]),
     "close_early", WorkflowStatus.ERROR),
    ("revise_critical", lambda: model_output(REVISE, violations=[violation(CRITICAL)]), "close_early", WorkflowStatus.ERROR),
    ("pass_error", lambda: model_output(PASS, violations=[violation(ERROR)]), "close_early", WorkflowStatus.NEEDS_REVIEW),
    ("pass_error_human_review", lambda: model_output(PASS, violations=[violation(ERROR, human_review_required=True)]),
     "close_early", WorkflowStatus.NEEDS_REVIEW),
    ("pass_gaps", lambda: model_output(PASS, gaps=GAPS), "close_early", WorkflowStatus.NEEDS_REVIEW),
    ("pass_warning_gaps", lambda: model_output(PASS, violations=[violation(WARNING)], gaps=GAPS),
     "close_early", WorkflowStatus.NEEDS_REVIEW),
    ("confidence_high_gaps", lambda: model_output(PASS, gaps=GAPS, confidence=1.0), "close_early", WorkflowStatus.NEEDS_REVIEW),
    ("pass_conflict", lambda: model_output(PASS, gaps=[CONFLICT]), "close_early", WorkflowStatus.NEEDS_REVIEW),   # Q5
    # controls: already right today, must stay right
    ("control_pass_clean", lambda: model_output(PASS), "logistics_dept", WorkflowStatus.ACTIVE),
    ("control_pass_warning", lambda: model_output(PASS, violations=[violation(WARNING)]), "logistics_dept", WorkflowStatus.ACTIVE),
    ("control_pass_confidence_zero", lambda: model_output(PASS, confidence=0.0), "logistics_dept", WorkflowStatus.ACTIVE),
    ("control_block_warning", lambda: model_output(BLOCK, violations=[violation(WARNING)]), "close_early", WorkflowStatus.ERROR),
    ("control_revise_warning", lambda: model_output(REVISE, violations=[violation(WARNING)]),
     "close_early", WorkflowStatus.NEEDS_REVIEW),
]


@pytest.mark.parametrize("case_id,make_output,route,status", A2_CASES, ids=[c[0] for c in A2_CASES])
@pytest.mark.asyncio
async def test_A2_accepted_decision_drives_the_route_after_travel(case_id, make_output, route, status):
    state, command, _ = await verify(make_output())
    after = {**state, **command.update}
    stored = after["travel_verification"]

    assert (route_after_travel(after), status_of(after)) == (route, status), \
        f"stored today: decision={plain(field(stored, 'decision'))}"
    # The stored verdict is only a PASS for the pair when the run may go on.
    assert is_pass_for(stored, after["final_selected_flight"], after["final_selected_accommodation"]) == (route == "logistics_dept")


# ---------------------------------------------------------------------------
# A3: the model cannot decide acceptance
# ---------------------------------------------------------------------------

def _verdict_schema_properties() -> set:
    schema = VerificationOutput.model_json_schema()
    ref = schema["properties"]["verdict"].get("$ref") or schema["properties"]["verdict"]["allOf"][0]["$ref"]
    name = ref.rsplit("/", 1)[-1]
    return set(schema["$defs"][name]["properties"])


def test_A3_model_output_schema_has_no_system_fields():
    offered = _verdict_schema_properties()
    system_only = set(SYSTEM_FIELDS) | {"verified_flight_id", "verified_accommodation_id"}
    assert offered & system_only == set(), "the structured-output schema lets the model fill system fields"
    assert {"decision", "violations", "evidence_gaps", "confidence", "feedback"} <= offered


@pytest.mark.asyncio
async def test_A3_acceptance_fields_sent_by_the_model_are_ignored():
    # Even if a model output carried "accepted" fields, the system decides from the content.
    output = model_output(PASS, violations=[violation(CRITICAL)],
                          accepted_decision=PASS, reason_category=R_ACCEPTED, triggered_rules=[])
    _, command, _ = await verify(output)
    stored = command.update["travel_verification"]
    assert contract_view(stored)["accepted_decision"] == plain(BLOCK)
    assert T_CRITICAL in (contract_view(stored)["triggered_rules"] or set())


@pytest.mark.asyncio
async def test_A3_control_flight_and_hotel_ids_are_set_by_code():
    output = model_output(PASS, verified_flight_id="model-flight", verified_accommodation_id="model-hotel")
    _, command, _ = await verify(output)
    stored = command.update["travel_verification"]
    assert (stored.verified_flight_id, stored.verified_accommodation_id) == ("fl-1", "h-1")


# ---------------------------------------------------------------------------
# B: fail closed - nothing unusable ever becomes a PASS
# ---------------------------------------------------------------------------

def _incomplete_view(rule: str, reason: str) -> dict:
    return {"proposed_decision": None, "accepted_decision": plain(INCOMPLETE), "violations": [],
            "evidence_gaps": [], "triggered_rules": {rule}, "reason_category": reason}


@pytest.mark.asyncio
async def test_B1_verifier_exception_is_incomplete_with_its_reason():
    state, command, verifier = await verify(error=RuntimeError("provider down"))
    stored = command.update["travel_verification"]
    assert verifier.calls == 1
    assert contract_view(stored) == _incomplete_view(T_EXCEPTION, R_EXCEPTION), \
        f"stored today: decision={plain(field(stored, 'decision'))}, feedback={field(stored, 'feedback')!r}"


INVALID_OUTPUTS = {
    "none": lambda: None,
    "plain_dict": lambda: {"verdict": {"decision": "pass"}},
    "plain_string": lambda: "pass",
    "unvalidated_output_and_verdict": lambda: VerificationOutput.model_construct(
        verdict=VerificationVerdict.model_construct(decision="pass", feedback="")),
    "output_with_dict_verdict": lambda: VerificationOutput.model_construct(verdict={"decision": "pass"}),
    "unknown_decision": lambda: VerificationOutput.model_construct(
        verdict=VerificationVerdict.model_construct(decision="approve", feedback="")),
}


@pytest.mark.parametrize("kind", list(INVALID_OUTPUTS))
@pytest.mark.asyncio
async def test_B2_invalid_output_is_incomplete_with_its_reason(kind):
    _, command, _ = await verify(INVALID_OUTPUTS[kind]())
    stored = command.update["travel_verification"]
    assert contract_view(stored) == _incomplete_view(T_INVALID_OUTPUT, R_INVALID_OUTPUT), \
        f"stored today: decision={plain(field(stored, 'decision'))}, feedback={field(stored, 'feedback')!r}"


@pytest.mark.parametrize("missing", ["hotel", "flight"])
@pytest.mark.asyncio
async def test_B3_missing_selection_is_incomplete_without_calling_the_model(missing):
    state = travel_state(**{missing: None})
    verifier = ScriptedVerifier(model_output(PASS))
    command = await _run_verify_travel(state, verifier)
    stored = command.update["travel_verification"]
    assert verifier.calls == 0
    assert contract_view(stored) == _incomplete_view(T_MISSING_SELECTION, R_MISSING_SELECTION)


@pytest.mark.parametrize("kind", ["exception", "missing_selection"])
@pytest.mark.asyncio
async def test_B4_control_unusable_results_already_fail_closed(kind):
    # Today's protection (R2): these are INCOMPLETE and stop before logistics.
    # Invalid output is covered, for every kind, by B9.
    if kind == "exception":
        state, command, _ = await verify(error=RuntimeError("provider down"))
    else:
        state = travel_state(hotel=None)
        command = await _run_verify_travel(state, ScriptedVerifier(model_output(PASS)))
    after = {**state, **command.update}
    assert after["travel_verification"].decision == INCOMPLETE
    assert route_after_travel(after) == "close_early"
    assert status_of(after) == WorkflowStatus.NEEDS_REVIEW


@pytest.mark.asyncio
async def test_B5_verifier_timeout_is_incomplete_within_the_configured_limit(agents, monkeypatch):
    # Q2: VERIFIER_TIMEOUT_SECONDS is the overall limit on one verifier call (any SDK
    # transport retries happen inside it). The scripted verifier hangs far past it.
    monkeypatch.setenv(VERIFIER_TIMEOUT_ENV, "0.3")
    config = AppConfig.from_env()
    hanging = ScriptedVerifier(model_output(PASS), hang_seconds=30, config=config)
    monkeypatch.setattr(travel_subgraph, "VerificationAgent", lambda cfg: hanging)
    app = graph_module.create_main_graph(config, checkpointer=memory_checkpointer(), enable_interrupts=True)

    async def to_travel_verdict():
        async for _ in app.astream(start_dated(), CONFIG, stream_mode="updates"):
            pass
        async for _ in app.astream(None, CONFIG, stream_mode="updates"):   # approve the medical plan
            pass

    began = time.monotonic()
    try:
        await asyncio.wait_for(to_travel_verdict(), timeout=8)
    except asyncio.TimeoutError:
        pytest.fail(f"the verifier call is not bounded by {VERIFIER_TIMEOUT_ENV}=0.3: still waiting after 8 s")
    elapsed = time.monotonic() - began
    snapshot = await app.aget_state(CONFIG)
    stored = snapshot.values.get("travel_verification")

    assert hanging.calls == 1
    assert elapsed < 5
    assert contract_view(stored) == {**_incomplete_view(T_TIMEOUT, R_TIMEOUT)}
    assert snapshot.next == ()                       # stopped, not offered for approval


# B6 (old PASS without accepted_decision is not a pass) is asserted on the real
# pre-P0-1 bytes in test_p01_legacy_checkpoints.py::test_D3_old_pass_is_not_an_accepted_pass.


def test_B7_control_a_pass_for_another_pair_is_not_a_pass():
    other = VerificationVerdict(decision=PASS, verified_flight_id="fl-1", verified_accommodation_id="h-2")
    state = dated_travel_state()
    assert is_pass_for(other, state["final_selected_flight"], state["final_selected_accommodation"]) is False


# B8 (a model PASS that fails acceptance is not a pass for the pair) is asserted in
# test_p01_multi_violation.py::test_N10a_a_valid_looking_model_pass_is_not_an_accepted_pass.


@pytest.mark.parametrize("kind", list(INVALID_OUTPUTS))
@pytest.mark.asyncio
async def test_B9_control_malformed_output_is_not_retried(kind):
    # Q6: retries are allowed only for SDK transport errors, inside the verifier call.
    # A malformed model output gets exactly one call, then INCOMPLETE and a stop.
    state, command, verifier = await verify(INVALID_OUTPUTS[kind]())
    after = {**state, **command.update}
    assert verifier.calls == 1
    assert after["travel_verification"].decision == INCOMPLETE
    assert route_after_travel(after) == "close_early"
    assert status_of(after) == WorkflowStatus.NEEDS_REVIEW
