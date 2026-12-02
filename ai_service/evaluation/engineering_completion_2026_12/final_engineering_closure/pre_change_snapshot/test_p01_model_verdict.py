# ai_service/test/agentic/test_p01_model_verdict.py
"""P0-1 S2 (E1): ModelVerdict is the model's proposal, VerificationVerdict the stored verdict.

Approved 2026-11-11:
- ModelVerdict is the base class and the verifier's structured-output schema;
  VerificationVerdict inherits from it and adds the system-owned fields.
- VerificationOutput.verdict accepts any ModelVerdict, so FakeVerifier's
  VerificationVerdict keeps working.
- System-owned fields (proposed/accepted decision, reason_category,
  triggered_rules, the pair ids) never come from model output.
- Old checkpoints keep loading.

S2 only changes the models and lets the verifier step take a plain ModelVerdict
(the S2 shim in _usable_verdict). It does not decide acceptance: assertions on
the verifier step say what must never happen (an injected value surviving), not
which value S3 will store.
"""
import json

import pytest
from langchain.agents.structured_output import ProviderStrategy, ProviderStrategyBinding
from langchain_core.messages import AIMessage

from ai_service.src.agentic.graph.checkpointing import make_serializer
from ai_service.src.agentic.graph.graph import route_after_travel
from ai_service.src.agentic.graph.subgraphs.travel_subgraph import _run_verify_travel
from ai_service.src.agentic.models.verification import (
    MODEL_VERDICT_FIELDS,
    ModelVerdict,
    ReasonCategory,
    TriggeredRule,
    VerificationDecision,
    VerificationOutput,
    VerificationVerdict,
)

import p01_support
from p01_support import (
    BLOCK, CRITICAL, HUMAN_REVIEW, PASS, SYSTEM_FIELDS, WARNING, ScriptedVerifier, plain, dated_travel_state,
    travel_state, violation,
)
from test_p01_legacy_checkpoints import VERDICTS, legacy_verdict

MODEL_OWNED = {"decision", "violations", "evidence_gaps", "confidence", "feedback"}
PAIR_FIELDS = ("verified_flight_id", "verified_accommodation_id")

# Values a model (or a verifier handing back a VerificationVerdict) might try to set.
# None of them is what the system would store for a clean PASS, now or after S3.
INJECTED = {
    "proposed_decision": "block",
    "accepted_decision": "human_review",
    "reason_category": "model_human_review",
    "triggered_rules": ["verifier_timeout"],
    "verified_flight_id": "model-flight",
    "verified_accommodation_id": "model-hotel",
}


def parse_like_the_verifier_agent(payload: dict) -> VerificationOutput:
    """The exact parse the real VerificationAgent uses (ProviderStrategy on VerificationOutput)."""
    binding = ProviderStrategyBinding.from_schema_spec(ProviderStrategy(schema=VerificationOutput).schema_spec)
    return binding.parse(AIMessage(content=json.dumps(payload)))


def model_payload(decision="pass", **extra) -> dict:
    return {"verdict": {"decision": decision, "violations": [], "evidence_gaps": [], "feedback": "ok", **extra}}


# ---------------------------------------------------------------------------
# The classes
# ---------------------------------------------------------------------------

def test_S2_verification_verdict_inherits_from_model_verdict():
    assert issubclass(VerificationVerdict, ModelVerdict)
    assert set(MODEL_VERDICT_FIELDS) == MODEL_OWNED
    assert set(ModelVerdict.model_fields) == MODEL_OWNED                    # nothing system-owned
    assert "medical_recovery" not in ModelVerdict.model_fields              # S6-B1: never model output
    # S6-B1 D4 (approved 2026-11-11): the medical recovery check is system-owned too.
    # IC-2 (2026-12-02): the deterministic intent checks are system-owned too, never model output.
    assert "intent_checks" not in ModelVerdict.model_fields
    assert set(VerificationVerdict.model_fields) - MODEL_OWNED == (
        set(SYSTEM_FIELDS) | set(PAIR_FIELDS) | {"medical_recovery", "intent_checks"})


def test_S2_approved_reason_and_rule_names():
    # The enums hold exactly the names the P0-1 tests use (Q3), plus not_verified as a
    # reason (E6) and as its rule (approved with S3).
    reasons = {v for k, v in vars(p01_support).items() if k.startswith("R_")}
    rules = {v for k, v in vars(p01_support).items() if k.startswith("T_")}
    assert {r.value for r in ReasonCategory} == reasons | {"not_verified"}
    assert {r.value for r in TriggeredRule} == rules | {"not_verified"}


def test_S2_system_fields_default_to_empty():
    verdict = VerificationVerdict(decision=PASS)
    assert (verdict.proposed_decision, verdict.accepted_decision, verdict.reason_category) == (None, None, None)
    assert verdict.triggered_rules == []
    assert verdict.confidence is None                     # missing confidence is None, never 1.0


def test_S2_system_fields_only_take_approved_values():
    with pytest.raises(ValueError):
        VerificationVerdict(decision=PASS, reason_category="looks_fine")
    with pytest.raises(ValueError):
        VerificationVerdict(decision=PASS, triggered_rules=["made_up_rule"])


# ---------------------------------------------------------------------------
# Model output cannot carry system-owned fields
# ---------------------------------------------------------------------------

def test_S2_real_parse_path_yields_a_plain_model_verdict_without_system_fields():
    output = parse_like_the_verifier_agent(model_payload(**INJECTED))
    assert type(output.verdict) is ModelVerdict
    assert output.verdict.decision is VerificationDecision.PASS
    for name in INJECTED:
        assert not hasattr(output.verdict, name), f"model output kept the system field {name}"


def test_S2_from_model_verdict_copies_only_model_owned_fields():
    source = VerificationVerdict(decision=PASS, violations=[violation(WARNING)], evidence_gaps=["gap"],
                                 confidence=0.4, feedback="fine", **INJECTED)
    stored = VerificationVerdict.from_model_verdict(source)

    assert {name: getattr(stored, name) for name in MODEL_OWNED} == \
           {name: getattr(source, name) for name in MODEL_OWNED}
    assert (stored.proposed_decision, stored.accepted_decision, stored.reason_category) == (None, None, None)
    assert stored.triggered_rules == []
    assert (stored.verified_flight_id, stored.verified_accommodation_id) == (None, None)


# ---------------------------------------------------------------------------
# The verifier step (S2 shim in _usable_verdict)
# ---------------------------------------------------------------------------

async def _stored(output):
    state = dated_travel_state()
    command = await _run_verify_travel(state, ScriptedVerifier(output))
    return state, {**state, **command.update}


@pytest.mark.asyncio
async def test_S2_verifier_step_accepts_a_plain_model_verdict_from_the_real_parse_path():
    state, after = await _stored(parse_like_the_verifier_agent(model_payload()))
    stored = after["travel_verification"]

    assert type(stored) is VerificationVerdict                             # converted for storage
    assert stored.decision is VerificationDecision.PASS
    assert (stored.verified_flight_id, stored.verified_accommodation_id) == ("fl-1", "h-1")   # set by code
    assert route_after_travel(after) == "logistics_dept"                   # same route as before S2


@pytest.mark.asyncio
async def test_S2_injected_system_fields_never_reach_the_stored_verdict():
    # Both ways in: extra keys in the model's JSON, and a verifier returning a
    # VerificationVerdict that already carries values.
    for output in (parse_like_the_verifier_agent(model_payload(**INJECTED)),
                   VerificationOutput(verdict=VerificationVerdict(decision=PASS, feedback="ok", **INJECTED))):
        _, after = await _stored(output)
        stored = after["travel_verification"]
        assert plain(stored.proposed_decision) != INJECTED["proposed_decision"]
        assert plain(stored.accepted_decision) != INJECTED["accepted_decision"]
        assert plain(stored.reason_category) != INJECTED["reason_category"]
        assert not {plain(r) for r in stored.triggered_rules} & set(INJECTED["triggered_rules"])
        assert (stored.verified_flight_id, stored.verified_accommodation_id) == ("fl-1", "h-1")


@pytest.mark.parametrize("decision,route", [(PASS, "logistics_dept"), (BLOCK, "close_early"),
                                            (HUMAN_REVIEW, "close_early")])
@pytest.mark.asyncio
async def test_S2_control_existing_verification_verdict_inputs_still_work(decision, route):
    # What FakeVerifier returns: a VerificationOutput carrying a VerificationVerdict.
    output = VerificationOutput(verdict=VerificationVerdict(decision=decision, feedback="hotel is 40 km away",
                                                            violations=[violation(CRITICAL)] if decision == BLOCK else []))
    assert isinstance(output.verdict, VerificationVerdict)                 # kept as given, not coerced
    _, after = await _stored(output)
    stored = after["travel_verification"]

    assert stored.decision is decision
    assert stored.feedback == "hotel is 40 km away"
    assert route_after_travel(after) == route


# ---------------------------------------------------------------------------
# Checkpoints
# ---------------------------------------------------------------------------

def test_S2_new_verdict_round_trips_through_the_checkpoint_serializer():
    verdict = VerificationVerdict(
        decision=VerificationDecision.BLOCK, violations=[violation(CRITICAL)], evidence_gaps=["conflict: dates"],
        confidence=0.7, feedback="f", proposed_decision=VerificationDecision.PASS,
        accepted_decision=VerificationDecision.BLOCK, reason_category=ReasonCategory.CRITICAL_VIOLATION,
        triggered_rules=[TriggeredRule.CRITICAL_VIOLATION], verified_flight_id="fl-1",
        verified_accommodation_id="h-1")
    serializer = make_serializer()

    restored = serializer.loads_typed(serializer.dumps_typed(verdict))

    assert type(restored) is VerificationVerdict
    assert restored == verdict
    assert restored.reason_category is ReasonCategory.CRITICAL_VIOLATION
    assert restored.triggered_rules == [TriggeredRule.CRITICAL_VIOLATION]


@pytest.mark.parametrize("name", sorted(VERDICTS["verdicts"]))
def test_S2_control_legacy_verdict_bytes_still_load_with_their_model_fields(name):
    # The pre-P0-1 bytes (commit 045948d) keep every model-owned value, including
    # the confidence the old code stored; only the new system fields are defaulted (D2).
    verdict = legacy_verdict(name)
    assert isinstance(verdict, VerificationVerdict) and isinstance(verdict, ModelVerdict)
    assert verdict.decision is VerificationDecision({"pass_with_pair": "pass"}.get(name, name))
    assert (verdict.verified_flight_id, verdict.verified_accommodation_id) == ("fl-1", "h-1")
    assert verdict.confidence == 1.0                                       # what the old default wrote
