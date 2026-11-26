# ai_service/test/agentic/test_p01_multi_violation.py
"""P0-1 (group M): verdicts with several violations and/or evidence gaps.

Written before the fix, from the P0-1A final decision matrix approved by the
project owner on 2026-11-08 (K1-K12, ND-1..ND-3). The cases with a single
violation are in test_p01_verdict_acceptance.py (A1); this file holds every
approved combination that A1 does not already cover.

How accepted_decision is computed (approved):
1. The model's BLOCK is kept; nothing lower can reduce it (K3).
2. CRITICAL with sufficient evidence -> BLOCK (A1, A5, K3, K4b). Evidence is
   insufficient when the verdict has evidence gaps or the model said INCOMPLETE;
   then -> HUMAN_REVIEW, never BLOCK and never PASS (K2, K8), also together with a
   plain ERROR (ND-3).
3. No CRITICAL: an ERROR or WARNING with human_review_required, or the model's
   HUMAN_REVIEW -> HUMAN_REVIEW (A3, K4a, K5, K6, K7a, ND-2: even with gaps).
4. A plain ERROR or the model's REVISE -> REVISE (A2, K1: gaps do not override it).
5. The model's INCOMPLETE -> INCOMPLETE; the model's PASS with gaps -> INCOMPLETE (A6).
6. Otherwise PASS. A plain WARNING is recorded only (D-3); INFO never takes part,
   even with human_review_required (K7b), and fires no rule.
Every violation, evidence gap and fired rule is kept (A7, A8); gaps never override
a decision set by violations (A7). Confidence plays no part.

reason_category (K9): the rule that produced accepted_decision; when the model's
decision and a system rule give the same result, the system rule. Insufficient
CRITICAL evidence is reported as evidence_gap when there are gaps (ND-1; Q4 for N18d),
and as critical_violation when the model said INCOMPLETE without gaps (Q4: N24f, N24h).

The result must not depend on the order of the violations (N29).

Q4 (2026-11-11) closes the last open reasons: N18d -> evidence_gap; N24f and
N24h -> critical_violation. Every cell now asserts its reason.
Q5: a conflict is an evidence gap ("conflict:" prefix), so the gap rules above
apply to it unchanged (single-violation conflict cases are in A1/A2).
Q7: every test here needed the acceptance step; the markers came off with it (S3).
"""
from dataclasses import dataclass, field as dc_field
from itertools import permutations
from typing import Any, List, Set

import pytest

from ai_service.src.agentic.graph.graph import route_after_travel
from ai_service.src.agentic.graph.subgraphs import travel_subgraph
from ai_service.src.agentic.graph.subgraphs.logistics_subgraph import check_travel_verified
from ai_service.src.agentic.graph.subgraphs.travel_subgraph import _run_verify_travel
from ai_service.src.agentic.models.verification import PolicySeverity, VerificationOutput, is_pass_for

from p01_support import (
    BLOCK, CRITICAL, ERROR, HUMAN_REVIEW, INCOMPLETE, PASS, REVISE, WARNING,
    R_ACCEPTED, R_CRITICAL, R_ERROR, R_EVIDENCE_GAP, R_EXCEPTION, R_HUMAN_REVIEW_REQUIRED,
    R_MODEL_BLOCK, R_MODEL_HUMAN_REVIEW, R_MODEL_INCOMPLETE, R_MODEL_REVISE,
    T_CRITICAL, T_ERROR, T_EVIDENCE_GAP, T_HUMAN_REVIEW_REQUIRED, T_MODEL_BLOCK, T_MODEL_HUMAN_REVIEW,
    T_MODEL_INCOMPLETE, T_MODEL_REVISE, T_WARNING,
    ScriptedVerifier, contract_view, field, model_output, plain, system_verdict, dated_travel_state,
    travel_state, violation,
)

INFO = PolicySeverity.INFO
GAPS = ["no road distance between hotel and clinic", "return date not given"]

# Short names for the violations used below (rule names differ so order is visible).
C = lambda: violation(CRITICAL, rule="c1")                                      # noqa: E731
Ch = lambda: violation(CRITICAL, human_review_required=True, rule="c2")          # noqa: E731
E = lambda: violation(ERROR, rule="e1")                                         # noqa: E731
Eh = lambda: violation(ERROR, human_review_required=True, rule="e2")             # noqa: E731
W = lambda: violation(WARNING, rule="w1")                                       # noqa: E731
Wh = lambda: violation(WARNING, human_review_required=True, rule="w2")           # noqa: E731
I = lambda: violation(INFO, rule="i1")                                          # noqa: E731,E741
Ih = lambda: violation(INFO, human_review_required=True, rule="i2")              # noqa: E731


@dataclass
class Cell:
    id: str            # test id (N-number) and what it covers
    basis: str         # approved rule(s) the expectation comes from
    decision: Any      # the model's decision
    violations: List[Any]
    gaps: bool
    accepted: Any
    rules: Set[str]
    reason: Any
    test_ids: List[str] = dc_field(default_factory=list)


MATRIX = [
    # --- model PASS ---------------------------------------------------------------------------
    Cell("N1_pass_error_gaps", "K1", PASS, [E], True, REVISE, {T_ERROR, T_EVIDENCE_GAP}, R_ERROR),
    Cell("N1b_pass_error_hr_gaps", "K1+A3", PASS, [Eh], True, HUMAN_REVIEW,
         {T_ERROR, T_HUMAN_REVIEW_REQUIRED, T_EVIDENCE_GAP}, R_HUMAN_REVIEW_REQUIRED),
    Cell("N13a_pass_info", "K7b", PASS, [I], False, PASS, set(), R_ACCEPTED),
    Cell("N13b_pass_info_hr", "K7b", PASS, [Ih], False, PASS, set(), R_ACCEPTED),
    Cell("N14a_pass_critical_error", "K3(i)", PASS, [C, E], False, BLOCK, {T_CRITICAL, T_ERROR}, R_CRITICAL),
    Cell("N15_pass_critical_error_hr", "D-2 (A5)", PASS, [C, Eh], False, BLOCK,
         {T_CRITICAL, T_ERROR, T_HUMAN_REVIEW_REQUIRED}, R_CRITICAL),
    Cell("N16_pass_error_and_error_hr", "K6", PASS, [E, Eh], False, HUMAN_REVIEW,
         {T_ERROR, T_HUMAN_REVIEW_REQUIRED}, R_HUMAN_REVIEW_REQUIRED),
    Cell("N17_pass_critical_error_warning", "K3(i)+D-3", PASS, [C, E, W], False, BLOCK,
         {T_CRITICAL, T_ERROR, T_WARNING}, R_CRITICAL),
    Cell("N18a_pass_critical_gaps", "K2+ND-1", PASS, [C], True, HUMAN_REVIEW, {T_CRITICAL, T_EVIDENCE_GAP},
         R_EVIDENCE_GAP),
    Cell("N18d_pass_critical_error_hr_gaps", "K2+A3+Q4", PASS, [C, Eh], True,
         HUMAN_REVIEW, {T_CRITICAL, T_ERROR, T_HUMAN_REVIEW_REQUIRED, T_EVIDENCE_GAP}, R_EVIDENCE_GAP),
    Cell("N19a_pass_critical_error_warning_gaps", "K2+ND-3+ND-1", PASS, [C, E, W], True, HUMAN_REVIEW,
         {T_CRITICAL, T_ERROR, T_WARNING, T_EVIDENCE_GAP}, R_EVIDENCE_GAP),
    Cell("N19b_pass_critical_error_gaps", "K2+ND-3+ND-1", PASS, [C, E], True, HUMAN_REVIEW,
         {T_CRITICAL, T_ERROR, T_EVIDENCE_GAP}, R_EVIDENCE_GAP),
    Cell("N22a_pass_warning_hr", "K7a", PASS, [Wh], False, HUMAN_REVIEW, {T_WARNING, T_HUMAN_REVIEW_REQUIRED},
         R_HUMAN_REVIEW_REQUIRED),
    Cell("N22e_pass_warning_hr_gaps", "ND-2", PASS, [Wh], True, HUMAN_REVIEW,
         {T_WARNING, T_HUMAN_REVIEW_REQUIRED, T_EVIDENCE_GAP}, R_HUMAN_REVIEW_REQUIRED),
    Cell("N23_pass_critical_and_critical_hr", "D-1", PASS, [C, Ch], False, BLOCK,
         {T_CRITICAL, T_HUMAN_REVIEW_REQUIRED}, R_CRITICAL),
    # --- model REVISE -------------------------------------------------------------------------
    Cell("N13d_revise_info_hr", "K7b", REVISE, [Ih], False, REVISE, {T_MODEL_REVISE}, R_MODEL_REVISE),
    Cell("N14b_revise_critical_error", "K3(i)", REVISE, [C, E], False, BLOCK,
         {T_MODEL_REVISE, T_CRITICAL, T_ERROR}, R_CRITICAL),
    Cell("N18b_revise_critical_gaps", "K2+ND-1", REVISE, [C], True, HUMAN_REVIEW,
         {T_MODEL_REVISE, T_CRITICAL, T_EVIDENCE_GAP}, R_EVIDENCE_GAP),
    Cell("N19c_revise_critical_error_gaps", "K2+ND-3+ND-1", REVISE, [C, E], True, HUMAN_REVIEW,
         {T_MODEL_REVISE, T_CRITICAL, T_ERROR, T_EVIDENCE_GAP}, R_EVIDENCE_GAP),
    Cell("N21_revise_error_hr", "K5", REVISE, [Eh], False, HUMAN_REVIEW,
         {T_MODEL_REVISE, T_ERROR, T_HUMAN_REVIEW_REQUIRED}, R_HUMAN_REVIEW_REQUIRED),
    Cell("N21b_revise_error_hr_gaps", "K5+A7", REVISE, [Eh], True, HUMAN_REVIEW,
         {T_MODEL_REVISE, T_ERROR, T_HUMAN_REVIEW_REQUIRED, T_EVIDENCE_GAP}, R_HUMAN_REVIEW_REQUIRED),
    Cell("N22b_revise_warning_hr", "K7a", REVISE, [Wh], False, HUMAN_REVIEW,
         {T_MODEL_REVISE, T_WARNING, T_HUMAN_REVIEW_REQUIRED}, R_HUMAN_REVIEW_REQUIRED),
    Cell("N27_revise_error", "D-4+K9", REVISE, [E], False, REVISE, {T_MODEL_REVISE, T_ERROR}, R_ERROR),
    Cell("N27b_revise_error_gaps", "D-4+A7+K9", REVISE, [E], True, REVISE,
         {T_MODEL_REVISE, T_ERROR, T_EVIDENCE_GAP}, R_ERROR),
    # --- model HUMAN_REVIEW -------------------------------------------------------------------
    Cell("N2a_human_review_error", "K4a", HUMAN_REVIEW, [E], False, HUMAN_REVIEW,
         {T_MODEL_HUMAN_REVIEW, T_ERROR}, R_MODEL_HUMAN_REVIEW),
    Cell("N2b_human_review_error_gaps", "K4a+A7", HUMAN_REVIEW, [E], True, HUMAN_REVIEW,
         {T_MODEL_HUMAN_REVIEW, T_ERROR, T_EVIDENCE_GAP}, R_MODEL_HUMAN_REVIEW),
    Cell("N18c_human_review_critical_gaps", "K2+K9+ND-1", HUMAN_REVIEW, [C], True, HUMAN_REVIEW,
         {T_MODEL_HUMAN_REVIEW, T_CRITICAL, T_EVIDENCE_GAP}, R_EVIDENCE_GAP),
    Cell("N19d_human_review_critical_error_gaps", "K2+K4a+ND-3+ND-1", HUMAN_REVIEW, [C, E], True, HUMAN_REVIEW,
         {T_MODEL_HUMAN_REVIEW, T_CRITICAL, T_ERROR, T_EVIDENCE_GAP}, R_EVIDENCE_GAP),
    Cell("N20a_human_review_critical", "K4b", HUMAN_REVIEW, [C], False, BLOCK,
         {T_MODEL_HUMAN_REVIEW, T_CRITICAL}, R_CRITICAL),
    Cell("N20b_human_review_critical_error", "K4b+K3(i)", HUMAN_REVIEW, [C, E], False, BLOCK,
         {T_MODEL_HUMAN_REVIEW, T_CRITICAL, T_ERROR}, R_CRITICAL),
    Cell("N22c_human_review_warning_hr", "K7a+K9", HUMAN_REVIEW, [Wh], False, HUMAN_REVIEW,
         {T_MODEL_HUMAN_REVIEW, T_WARNING, T_HUMAN_REVIEW_REQUIRED}, R_HUMAN_REVIEW_REQUIRED),
    Cell("N26_human_review_error_hr", "D-4+K9", HUMAN_REVIEW, [Eh], False, HUMAN_REVIEW,
         {T_MODEL_HUMAN_REVIEW, T_ERROR, T_HUMAN_REVIEW_REQUIRED}, R_HUMAN_REVIEW_REQUIRED),
    Cell("N30_human_review_warning", "D-3", HUMAN_REVIEW, [W], False, HUMAN_REVIEW,
         {T_MODEL_HUMAN_REVIEW, T_WARNING}, R_MODEL_HUMAN_REVIEW),
    # --- model BLOCK ----------------------------------------------------------------------------
    Cell("N3_block_error", "K3(ii)", BLOCK, [E], False, BLOCK, {T_MODEL_BLOCK, T_ERROR}, R_MODEL_BLOCK),
    Cell("N3b_block_error_hr", "K3(ii)", BLOCK, [Eh], False, BLOCK,
         {T_MODEL_BLOCK, T_ERROR, T_HUMAN_REVIEW_REQUIRED}, R_MODEL_BLOCK),
    Cell("N13c_block_info", "K7b", BLOCK, [I], False, BLOCK, {T_MODEL_BLOCK}, R_MODEL_BLOCK),
    Cell("N22d_block_warning_hr", "K3+K7a", BLOCK, [Wh], False, BLOCK,
         {T_MODEL_BLOCK, T_WARNING, T_HUMAN_REVIEW_REQUIRED}, R_MODEL_BLOCK),
    Cell("N25_block_critical_gaps", "A7+K3+K9", BLOCK, [C], True, BLOCK,
         {T_MODEL_BLOCK, T_CRITICAL, T_EVIDENCE_GAP}, R_MODEL_BLOCK),
    Cell("N25b_block_critical_error_warning_gaps", "A7+K3+K9", BLOCK, [C, E, W], True, BLOCK,
         {T_MODEL_BLOCK, T_CRITICAL, T_ERROR, T_WARNING, T_EVIDENCE_GAP}, R_MODEL_BLOCK),
    Cell("N28_block_critical", "D-4+K9", BLOCK, [C], False, BLOCK, {T_MODEL_BLOCK, T_CRITICAL}, R_CRITICAL),
    # --- model INCOMPLETE -----------------------------------------------------------------------
    Cell("N24a_incomplete", "K9 (closes A1 'incomplete' reason)", INCOMPLETE, [], False, INCOMPLETE,
         {T_MODEL_INCOMPLETE}, R_MODEL_INCOMPLETE),
    Cell("N24b_incomplete_gaps", "K9 (closes A1 'incomplete_gaps' reason)", INCOMPLETE, [], True, INCOMPLETE,
         {T_MODEL_INCOMPLETE, T_EVIDENCE_GAP}, R_MODEL_INCOMPLETE),
    Cell("N24c_incomplete_error", "K8", INCOMPLETE, [E], False, REVISE, {T_MODEL_INCOMPLETE, T_ERROR}, R_ERROR),
    Cell("N24d_incomplete_error_gaps", "K8+K1", INCOMPLETE, [E], True, REVISE,
         {T_MODEL_INCOMPLETE, T_ERROR, T_EVIDENCE_GAP}, R_ERROR),
    Cell("N24e_incomplete_error_hr", "K8+A3", INCOMPLETE, [Eh], False, HUMAN_REVIEW,
         {T_MODEL_INCOMPLETE, T_ERROR, T_HUMAN_REVIEW_REQUIRED}, R_HUMAN_REVIEW_REQUIRED),
    Cell("N24f_incomplete_critical", "K8+Q4", INCOMPLETE, [C], False, HUMAN_REVIEW,
         {T_MODEL_INCOMPLETE, T_CRITICAL}, R_CRITICAL),
    Cell("N24g_incomplete_critical_gaps", "K8+ND-1", INCOMPLETE, [C], True, HUMAN_REVIEW,
         {T_MODEL_INCOMPLETE, T_CRITICAL, T_EVIDENCE_GAP}, R_EVIDENCE_GAP),
    Cell("N24h_incomplete_critical_error", "K8+ND-3+Q4", INCOMPLETE, [C, E], False,
         HUMAN_REVIEW, {T_MODEL_INCOMPLETE, T_CRITICAL, T_ERROR}, R_CRITICAL),
    Cell("N22f_incomplete_warning_hr", "ND-2", INCOMPLETE, [Wh], False, HUMAN_REVIEW,
         {T_MODEL_INCOMPLETE, T_WARNING, T_HUMAN_REVIEW_REQUIRED}, R_HUMAN_REVIEW_REQUIRED),
]


async def _stored(decision, violations, gaps):
    output = model_output(decision, violations=violations, gaps=GAPS if gaps else [])
    command = await _run_verify_travel(dated_travel_state(), ScriptedVerifier(output))
    return command.update["travel_verification"]


def _expected(cell: Cell, violations) -> dict:
    return {
        "proposed_decision": plain(cell.decision),
        "accepted_decision": plain(cell.accepted),
        "violations": [v.model_dump() for v in violations],
        "evidence_gaps": GAPS if cell.gaps else [],
        "triggered_rules": cell.rules,
        "reason_category": cell.reason,
    }


def _compare(cell: Cell, stored, violations):
    expected, actual = _expected(cell, violations), contract_view(stored)
    assert actual == expected, f"[{cell.basis}] stored today: decision={plain(field(stored, 'decision'))}"
    # Rule 8: the compatibility field always equals the accepted decision (N11).
    assert plain(field(stored, "decision")) == plain(cell.accepted)
    # Rule 9: confidence was not given, so it is None (never a default 1.0).
    assert field(stored, "confidence") is None


# ---------------------------------------------------------------------------
# M1: every approved multi-signal cell
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("cell", MATRIX, ids=lambda c: c.id)
@pytest.mark.asyncio
async def test_M1_combination_is_accepted_as_approved(cell):
    violations = [make() for make in cell.violations]
    stored = await _stored(cell.decision, violations, cell.gaps)
    _compare(cell, stored, violations)


# Insufficient CRITICAL evidence must never become BLOCK or PASS (K2, K8): M1 asserts the
# full verdict; this keeps the safety guarantee visible as its own failure.
INSUFFICIENT_CRITICAL = [c for c in MATRIX if any(m in (C, Ch) for m in c.violations)
                         and (c.gaps or c.decision == INCOMPLETE) and c.decision != BLOCK]


@pytest.mark.parametrize("cell", INSUFFICIENT_CRITICAL, ids=lambda c: c.id)
@pytest.mark.asyncio
async def test_M2_insufficient_critical_evidence_is_neither_block_nor_pass(cell):
    stored = await _stored(cell.decision, [make() for make in cell.violations], cell.gaps)
    assert plain(field(stored, "accepted_decision")) not in (plain(BLOCK), plain(PASS))
    assert plain(field(stored, "accepted_decision")) == plain(HUMAN_REVIEW)


# ---------------------------------------------------------------------------
# N29: the order of the violations does not change anything
# ---------------------------------------------------------------------------

ORDER_CASES = [(cell, order) for cell in MATRIX if len(cell.violations) > 1
               for order in permutations(range(len(cell.violations)))]


@pytest.mark.parametrize("cell,order", ORDER_CASES,
                         ids=[f"{c.id}-{''.join(map(str, o))}" for c, o in ORDER_CASES])
@pytest.mark.asyncio
async def test_N29_violation_order_does_not_change_the_result(cell, order):
    violations = [cell.violations[i]() for i in order]
    stored = await _stored(cell.decision, violations, cell.gaps)
    # Same accepted decision, reason and rules for every order; the violations are
    # kept exactly in the order the model gave them.
    _compare(cell, stored, violations)


# ---------------------------------------------------------------------------
# N10-N12: interfaces around acceptance
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_N10a_a_valid_looking_model_pass_is_not_an_accepted_pass():
    output = model_output(PASS, violations=[C()])
    assert output.is_valid is True              # the model's own claim, unchanged
    state = dated_travel_state()
    command = await _run_verify_travel(state, ScriptedVerifier(output))
    after = {**state, **command.update}
    stored = after["travel_verification"]
    assert is_pass_for(stored, after["final_selected_flight"], after["final_selected_accommodation"]) is False
    assert route_after_travel(after) == "close_early"


# N10b (a text search for ".is_valid" in the routing sources) was removed: it asserted on
# source text, not behaviour. N10a and the A2 route cases fail if routing ever trusts
# the model's own PASS.


def _system_incomplete_paths():
    async def exception():
        command = await _run_verify_travel(dated_travel_state(), ScriptedVerifier(error=RuntimeError("down")))
        return command.update["travel_verification"]

    async def invalid_output():
        command = await _run_verify_travel(dated_travel_state(), ScriptedVerifier(None))
        return command.update["travel_verification"]

    async def missing_selection():
        command = await _run_verify_travel(travel_state(hotel=None), ScriptedVerifier(model_output(PASS)))
        return command.update["travel_verification"]

    async def logistics_entry_check():
        state = travel_state(verdict=system_verdict(decision=PASS))      # old PASS, no accepted_decision
        command = check_travel_verified(state)
        return (command.update or {}).get("travel_verification")   # None today: the old PASS is let through

    return {"exception": exception, "invalid_output": invalid_output,
            "missing_selection": missing_selection, "logistics_entry_check": logistics_entry_check}


@pytest.mark.parametrize("path", list(_system_incomplete_paths()))
@pytest.mark.asyncio
async def test_N11_system_made_verdicts_have_decision_equal_to_accepted(path):
    stored = await _system_incomplete_paths()[path]()
    assert plain(field(stored, "accepted_decision")) == plain(INCOMPLETE)
    assert plain(field(stored, "decision")) == plain(field(stored, "accepted_decision"))


@pytest.mark.asyncio
async def test_N12_a_failure_inside_acceptance_is_incomplete_never_pass(monkeypatch):
    # K10: an unexpected combination makes accept_verdict raise; the existing
    # verifier_exception path turns it into INCOMPLETE. U1 must call accept_verdict
    # through the travel_subgraph module namespace so this patch reaches it.
    # Interface contract (implementation-coupled by design): the function name
    # `accept_verdict` and its lookup through travel_subgraph.
    def broken(*_args, **_kwargs):
        raise RuntimeError("unexpected combination")

    monkeypatch.setattr(travel_subgraph, "accept_verdict", broken, raising=False)
    verifier = ScriptedVerifier(model_output(PASS))
    command = await _run_verify_travel(dated_travel_state(), verifier)
    stored = command.update["travel_verification"]
    assert verifier.calls == 1
    assert plain(field(stored, "accepted_decision")) == plain(INCOMPLETE)
    assert plain(field(stored, "reason_category")) == R_EXCEPTION
