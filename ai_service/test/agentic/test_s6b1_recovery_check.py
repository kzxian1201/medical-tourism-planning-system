# ai_service/test/agentic/test_s6b1_recovery_check.py
"""S6-B1: deterministic medical recovery check, recovery-day provenance and coercion.

Synthetic data only. The check is date arithmetic on planning data; nothing
here is clinical validation.

Approved rules (project owner, 2026-11-11):
- available_recovery_days = return_date - treatment_date;
- missing or invalid evidence -> INCOMPLETE; return_date <= departure_date -> INCOMPLETE;
- treatment_date outside departure_date <= t < return_date -> BLOCK;
- too few days -> BLOCK; enough -> PASS for this check only;
- required_recovery_days counts only when the planner attested it (S6-B1 Q1/M1):
  every plan stored before S6-B1 is unverified, whatever its value.

Re-baselined for strict Q6 (P7-RM-23, 2026-11-25): the required period now comes
only from an approved recovery evidence entry. check() below models "a reviewer
approved the attested value for this plan" with a synthetic registry, so the
date arithmetic tests are unchanged; the strict tests at the end show that the
planner's value alone (0 included) never passes.
"""
import copy
import json

import ormsgpack
import pytest
from pydantic import ValidationError
from langchain.agents.structured_output import _SchemaSpec, _parse_with_schema
from langgraph.checkpoint.serde.jsonplus import EXT_PYDANTIC_V2, _msgpack_enc

from ai_service.src.agentic.graph.checkpointing import make_serializer
from ai_service.src.agentic.models import MedicalPlanningOutput
from ai_service.src.agentic.models import medical as medical_models
from ai_service.src.agentic.models.medical import MedicalPlanOption, stamp_recovery_provenance
from ai_service.src.agentic.models.medical_recovery import (
    MedicalRecoveryCheck, RecoveryOutcome, RecoveryRule, check_medical_recovery)
from ai_service.src.agentic.models.profile import TripContext

PASS, BLOCK, INCOMPLETE = RecoveryOutcome.PASS, RecoveryOutcome.BLOCK, RecoveryOutcome.INCOMPLETE
R = RecoveryRule
DEP, RET = "2026-12-01", "2026-12-20"
CLINICAL_WORDS = ("safe to fly", "fit to fly", "fitness to fly", "medically cleared", "medically safe", "cleared to fly")


def trip(treatment="2026-12-03", departure=DEP, ret=RET):
    """The profile's trip. A value the model would reject is built the way a checkpoint
    load falls back to it (model_construct), i.e. as restored, unvalidated state."""
    values = {"treatment_date": treatment, "departure_date": departure, "return_date": ret}
    try:
        return TripContext(**values)
    except ValidationError:
        return TripContext.model_construct(**{**TripContext().model_dump(), **values})


def plan(days=7, plan_id="kl-1"):
    """A plan as the medical planner stores it: parsed, then stamped."""
    kwargs = {"id": plan_id} if days is None else {"id": plan_id, "required_recovery_days": days}
    return stamp_recovery_provenance(MedicalPlanOption(**kwargs))


def evidence_for(p):
    """A synthetic registry holding evidence equal to the plan's attested value, if any."""
    from recovery_evidence_support import EMPTY_REGISTRY, TEST_EVIDENCE
    from ai_service.src.agentic.models.recovery_evidence import RecoveryEvidenceRegistry
    get = (lambda k: p.get(k)) if isinstance(p, dict) else (lambda k: getattr(p, k, None))
    days = get("required_recovery_days")
    if p is None or get("recovery_days_attested") is not True or type(days) is not int or days < 0:
        return EMPTY_REGISTRY
    entry = TEST_EVIDENCE.model_copy(update={"evidence_id": "TEST-ONLY-UNIT", "treatment_entity_id": None,
                                             "synthetic_plan_id": get("id"), "min_recovery_days": days})
    return RecoveryEvidenceRegistry([entry], origin="test-unit", synthetic=True)


def check(t=None, p="default", registry=None):
    p = plan() if p == "default" else p
    return check_medical_recovery(trip() if t is None else t, p, registry if registry is not None else evidence_for(p))


# ---------------------------------------------------------------------------
# U01-U08: evidence
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("field,rule", [
    ("treatment", R.TREATMENT_DATE_MISSING),   # U01
    ("departure", R.DEPARTURE_DATE_MISSING),   # U02
    ("ret", R.RETURN_DATE_MISSING),            # U03
])
@pytest.mark.parametrize("missing", [None, "", "   "])
def test_U01_U03_a_missing_date_is_incomplete(field, rule, missing):
    result = check(trip(**{field: missing}))
    assert (result.outcome, result.rule) == (INCOMPLETE, rule)
    assert result.available_days is None


@pytest.mark.parametrize("bad", ["early December", "2026-02-30", "20261201", "12/01/2026", "2026-12-1",
                                 "2026-12-01T00:00:00", 20261201])
@pytest.mark.parametrize("field,rule", [("treatment", R.TREATMENT_DATE_INVALID),
                                        ("departure", R.DEPARTURE_DATE_INVALID), ("ret", R.RETURN_DATE_INVALID)])
def test_U04_a_stored_invalid_date_is_incomplete_never_parsed_loosely(field, rule, bad):
    # Restored or legacy state can hold anything; the check re-validates it.
    result = check(trip(**{field: bad}))
    assert (result.outcome, result.rule) == (INCOMPLETE, rule)


@pytest.mark.parametrize("ret", ["2026-12-01", "2026-11-30"])
def test_U05_return_on_or_before_departure_is_incomplete(ret):
    result = check(trip(treatment="2026-12-01", ret=ret))
    assert (result.outcome, result.rule) == (INCOMPLETE, R.TRIP_DATE_RANGE_INVALID)
    assert result.field == "return_date" and result.gaps


@pytest.mark.parametrize("raw", [None, -1, "14", " 14 ", True, False, 7.0, 7.5, [], {}, "missing-key"])
def test_U06_unusable_recovery_days_are_incomplete(raw):
    # A dict plan bypasses the model validator, and even claims attestation:
    # the check validates the value itself.
    p = {"id": "kl-1", "recovery_days_attested": True}
    if raw != "missing-key":
        p["required_recovery_days"] = raw
    result = check(p=p)
    assert (result.outcome, result.rule) == (INCOMPLETE, R.RECOVERY_EVIDENCE_UNAVAILABLE)
    assert result.required_days is None


def test_U07_explicit_zero_from_the_planner_is_a_real_requirement():
    assert check(p=plan(0)).outcome is PASS
    # Zero days still needs the treatment inside the trip.
    assert check(trip(treatment=RET), plan(0)).outcome is BLOCK


def test_U08_no_selected_plan_is_incomplete():
    result = check(p=None)
    assert (result.outcome, result.rule) == (INCOMPLETE, R.MEDICAL_PLAN_MISSING)


def test_every_evidence_problem_is_reported_together():
    result = check(trip(treatment=None, departure="bad", ret=None), plan(None))
    assert result.outcome is INCOMPLETE
    assert result.gap_rules == [R.TREATMENT_DATE_MISSING, R.DEPARTURE_DATE_INVALID, R.RETURN_DATE_MISSING,
                                R.RECOVERY_EVIDENCE_UNAVAILABLE]
    assert result.rule is R.TREATMENT_DATE_MISSING and len(result.gaps) == 4


# ---------------------------------------------------------------------------
# U09-U18: treatment bounds and arithmetic (departure 12-01, return 12-20)
# ---------------------------------------------------------------------------

def test_U09_treatment_on_the_departure_day_is_inside_the_trip():
    result = check(trip(treatment=DEP))
    assert (result.outcome, result.available_days) == (PASS, 19)


@pytest.mark.parametrize("days,outcome", [(1, PASS), (7, BLOCK)])
def test_U10_treatment_the_day_before_return(days, outcome):
    result = check(trip(treatment="2026-12-19"), plan(days))
    assert (result.outcome, result.available_days) == (outcome, 1)


def test_U11_treatment_on_the_return_day_is_outside_the_trip():
    result = check(trip(treatment=RET))
    assert (result.outcome, result.rule) == (BLOCK, R.TREATMENT_OUTSIDE_TRIP)


def test_U12_treatment_before_departure_is_outside_the_trip():
    result = check(trip(treatment="2026-11-30"))
    assert (result.outcome, result.rule) == (BLOCK, R.TREATMENT_OUTSIDE_TRIP)


def test_U13_treatment_after_return_is_outside_the_trip():
    result = check(trip(treatment="2026-12-25"))
    assert (result.outcome, result.rule) == (BLOCK, R.TREATMENT_OUTSIDE_TRIP)


@pytest.mark.parametrize("treatment,available,outcome", [
    ("2026-12-14", 6, BLOCK),   # U14 one day short
    ("2026-12-13", 7, PASS),    # U15 exactly enough
    ("2026-12-12", 8, PASS),    # U16 one day more
])
def test_U14_U16_recovery_window_boundaries(treatment, available, outcome):
    result = check(trip(treatment=treatment), plan(7))
    assert (result.outcome, result.available_days, result.required_days) == (outcome, available, 7)
    if outcome is BLOCK:
        assert result.rule is R.RECOVERY_WINDOW_SHORT


@pytest.mark.parametrize("days,outcome", [(8, PASS), (9, BLOCK)])
def test_U17_leap_year_dates(days, outcome):
    result = check(trip(treatment="2028-02-27", departure="2028-02-20", ret="2028-03-06"), plan(days))
    assert (result.outcome, result.available_days) == (outcome, 8)   # 2028-02-29 exists


def test_U18_non_leap_year_dates():
    result = check(trip(treatment="2027-02-27", departure="2027-02-20", ret="2027-03-06"), plan(7))
    assert (result.outcome, result.available_days) == (PASS, 7)


def test_U19_the_budget_default_stay_is_never_used(monkeypatch):
    from ai_service.src.agentic.config import DomainConfig
    monkeypatch.setattr(DomainConfig, "default_recovery_days", 1, raising=False)
    assert check(p=plan(None)).outcome is INCOMPLETE                     # no fallback to any default
    assert check(trip(treatment="2026-12-14"), plan(7)).outcome is BLOCK  # unchanged arithmetic


def test_U20_trip_length_is_never_substituted_for_treatment_to_return():
    # The trip is 19 days long, far more than 7, but only 6 days follow the treatment.
    result = check(trip(treatment="2026-12-14"), plan(7))
    assert result.outcome is BLOCK and result.available_days == 6


def test_U21_model_dict_and_unvalidated_inputs_give_the_same_result():
    t_model = trip(treatment="2026-12-13")
    t_dict = t_model.model_dump()
    t_constructed = TripContext.model_construct(**t_dict)
    p_model = plan(7)
    p_dict = p_model.model_dump()
    p_constructed = MedicalPlanOption.model_construct(**p_dict)
    results = {check(t, p).model_dump_json() for t in (t_model, t_dict, t_constructed)
               for p in (p_model, p_dict, p_constructed)}
    assert len(results) == 1 and json.loads(results.pop())["outcome"] == "pass"


def test_U22_pure_inputs_unchanged_and_result_repeatable():
    t, p = trip(), plan(7)
    t_before, p_before = copy.deepcopy(t.model_dump()), copy.deepcopy(p.model_dump())
    first, second = check(t, p), check(t, p)
    assert first == second
    assert t.model_dump() == t_before and p.model_dump() == p_before


ALL_OUTCOME_CASES = [
    (trip(), plan(7)), (trip(treatment=None), plan(7)), (trip(ret=DEP), plan(7)),
    (trip(treatment=RET), plan(7)), (trip(treatment="2026-12-19"), plan(7)), (trip(), plan(None)),
]


@pytest.mark.parametrize("t,p", ALL_OUTCOME_CASES)
def test_U23_messages_make_no_clinical_claims(t, p):
    text = check(t, p).message.lower()
    assert not any(word in text for word in CLINICAL_WORDS)


@pytest.mark.parametrize("t,p,field_word", [
    (trip(treatment=None), plan(7), "treatment date"),
    (trip(departure=None), plan(7), "departure date"),
    (trip(ret="bad"), plan(7), "return date"),
    (trip(treatment=RET), plan(7), "treatment date"),
    (trip(treatment="2026-12-19"), plan(7), "return date"),
])
def test_U24_incomplete_and_block_messages_name_the_field_and_the_remedy(t, p, field_word):
    message = check(t, p).message
    assert field_word in message.lower()
    assert "Profile page" in message and "new plan" in message


# ---------------------------------------------------------------------------
# Provenance: only the planner can attest recovery days
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("supplied,expected_value,attested", [
    ("omitted", None, False),
    (0, 0, True),
    (7, 7, True),
    (None, None, False),
    (True, None, False),
    ("14", None, False),
    (7.0, None, False),
    (-1, None, False),
])
def test_PV1_stamp_through_the_real_structured_output_parser(supplied, expected_value, attested):
    raw = {"id": "x", "treatment_name": "T"}
    if supplied != "omitted":
        raw["required_recovery_days"] = supplied
    parsed = _parse_with_schema(MedicalPlanningOutput, "pydantic", {"medical_plan_options": [raw]})
    option = stamp_recovery_provenance(parsed.medical_plan_options[0])
    assert (option.required_recovery_days, option.recovery_days_attested) == (expected_value, attested)


@pytest.mark.parametrize("raw", [
    {"id": "x", "recovery_days_attested": True},                                   # flag, no value
    {"id": "x", "recovery_days_attested": True, "required_recovery_days": "14"},  # flag, invalid value
    {"id": "x", "recovery_days_attested": True, "required_recovery_days": True},
])
def test_PV2_a_model_supplied_flag_is_overwritten(raw):
    parsed = _parse_with_schema(MedicalPlanningOutput, "pydantic", {"medical_plan_options": [raw]})
    option = parsed.medical_plan_options[0]
    assert option.recovery_days_attested is True          # the parser alone would accept it...
    assert stamp_recovery_provenance(option).recovery_days_attested is False   # ...the stamp decides
    assert check(p=option).outcome is INCOMPLETE


def test_PV3_a_model_saying_false_for_a_supplied_value_is_overwritten_too():
    parsed = _parse_with_schema(MedicalPlanningOutput, "pydantic", {"medical_plan_options": [
        {"id": "x", "required_recovery_days": 7, "recovery_days_attested": False}]})
    assert stamp_recovery_provenance(parsed.medical_plan_options[0]).recovery_days_attested is True


def test_PV4_flag_hidden_from_the_llm_and_frontend_schemas_but_kept_in_dumps():
    assert "recovery_days_attested" not in json.dumps(_SchemaSpec(MedicalPlanningOutput).json_schema)
    assert "recovery_days_attested" not in json.dumps(MedicalPlanOption.model_json_schema(mode="serialization"))
    assert plan(7).model_dump()["recovery_days_attested"] is True


SERDE = make_serializer()


def _decode(kwargs):
    """Decode a stored MedicalPlanOption payload exactly as a checkpoint load does."""
    payload = ormsgpack.packb(ormsgpack.Ext(EXT_PYDANTIC_V2, _msgpack_enc(
        (medical_models.__name__, "MedicalPlanOption", kwargs, "model_validate_json"))))
    return SERDE.loads_typed(("msgpack", payload))


def test_PV5_attestation_survives_a_checkpoint_round_trip():
    for days in (0, 7):
        back = SERDE.loads_typed(SERDE.dumps_typed(plan(days)))
        assert isinstance(back, MedicalPlanOption)
        assert (back.required_recovery_days, back.recovery_days_attested) == (days, True)
        assert check(p=back).outcome is PASS


@pytest.mark.parametrize("stored", [0, 7, 1, 14])
def test_PV6_pre_b1_payloads_load_unverified_whatever_their_value(stored):
    # Before S6-B1 the stored dump had no flag; 0 may be a default, 1 may have been True,
    # 14 may have been "14" - the bytes cannot tell (read-only audit, 2026-11-11).
    legacy = {k: v for k, v in plan(7).model_dump().items() if k != "recovery_days_attested"}
    legacy["required_recovery_days"] = stored
    back = _decode(legacy)
    assert (back.required_recovery_days, back.recovery_days_attested) == (stored, False)
    result = check(p=back)
    assert (result.outcome, result.rule) == (INCOMPLETE, R.RECOVERY_EVIDENCE_UNAVAILABLE)


def test_PV7_a_payload_without_the_value_loads_as_none():
    legacy = {k: v for k, v in plan(7).model_dump().items()
              if k not in ("recovery_days_attested", "required_recovery_days")}
    assert _decode(legacy).required_recovery_days is None


@pytest.mark.parametrize("raw,expected", [
    (0, 0), (7, 7), (None, None), (True, None), (False, None), ("14", None), (" 14 ", None),
    (7.0, None), (7.5, None), (-1, None), ([], None), ({}, None),
])
def test_CO1_q1_validator_keeps_only_genuine_non_negative_ints(raw, expected):
    option = MedicalPlanOption(required_recovery_days=raw)       # never raises
    assert option.required_recovery_days == expected
    assert type(option.required_recovery_days) in (int, type(None))


def test_CO2_an_invalid_value_does_not_fail_the_rest_of_the_plan():
    parsed = _parse_with_schema(MedicalPlanningOutput, "pydantic", {"medical_plan_options": [
        {"id": "a", "required_recovery_days": "two weeks"}, {"id": "b", "required_recovery_days": 5}]})
    assert [o.id for o in parsed.medical_plan_options] == ["a", "b"]
    assert [o.required_recovery_days for o in parsed.medical_plan_options] == [None, 5]


def test_result_is_a_checkpointable_model():
    result = check(trip(treatment="2026-12-14"), plan(7))
    back = SERDE.loads_typed(SERDE.dumps_typed(result))
    assert isinstance(back, MedicalRecoveryCheck) and back == result


# ---------------------------------------------------------------------------
# Strict Q6 (P7-RM-23): the planner's value is never evidence
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("days", [0, 1, 7, 365])
def test_Q6_an_attested_planner_value_without_evidence_is_incomplete(days):
    from recovery_evidence_support import EMPTY_REGISTRY
    result = check(p=plan(days), registry=EMPTY_REGISTRY)
    assert (result.outcome, result.rule) == (INCOMPLETE, R.RECOVERY_EVIDENCE_UNAVAILABLE)
    assert result.required_days is None and result.planner_estimate_days == days
    assert "not used as evidence" in result.message


def test_Q6_missing_treatment_date_is_incomplete_even_with_evidence():
    result = check(trip(treatment=None), plan(7))
    assert (result.outcome, result.rule) == (INCOMPLETE, R.TREATMENT_DATE_MISSING)


def test_Q6_evidence_days_decide_not_the_planner():
    from recovery_evidence_support import TEST_EVIDENCE
    from ai_service.src.agentic.models.recovery_evidence import RecoveryEvidenceRegistry
    strict = RecoveryEvidenceRegistry([TEST_EVIDENCE.model_copy(update={
        "treatment_entity_id": None, "synthetic_plan_id": "kl-1", "min_recovery_days": 30})], synthetic=True)
    result = check(trip(treatment="2026-12-03"), plan(0), registry=strict)   # planner says 0
    assert (result.outcome, result.required_days, result.planner_estimate_days) == (BLOCK, 30, 0)
    assert result.evidence_id == TEST_EVIDENCE.evidence_id and result.evidence_synthetic is True


@pytest.mark.parametrize("status", ["pending", "revoked"])
def test_Q6_unapproved_evidence_never_counts(status):
    from recovery_evidence_support import TEST_EVIDENCE
    from ai_service.src.agentic.models.recovery_evidence import RecoveryEvidenceRegistry
    reg = RecoveryEvidenceRegistry([TEST_EVIDENCE.model_copy(update={
        "treatment_entity_id": None, "synthetic_plan_id": "kl-1", "status": status})], synthetic=True)
    assert check(p=plan(7), registry=reg).outcome is INCOMPLETE


def test_Q6_a_production_registry_binds_by_kb_treatment_only(tmp_path):
    from ai_service.src.agentic.models.recovery_evidence import RecoveryEvidenceRegistry
    good = {"evidence_id": "E1", "treatment_entity_id": "kb-t-1", "min_recovery_days": 7, "source_title": "S",
            "source_url": "https://example.org/s", "reviewed_by": "owner", "reviewed_on": "2026-11-25",
            "status": "approved"}
    by_plan = {**good, "evidence_id": "E2", "treatment_entity_id": None, "synthetic_plan_id": "kl-1"}
    untraceable = {**good, "evidence_id": "E3", "source_url": None}
    f = tmp_path / "reg.json"
    f.write_text(json.dumps({"entries": [good, by_plan, untraceable]}), encoding="utf-8")
    reg = RecoveryEvidenceRegistry.from_file(f)
    assert (len(reg), reg.rejected, reg.synthetic) == (1, 2, False)
    assert reg.lookup("kb-t-1").evidence_id == "E1"
    assert reg.lookup(None, "kl-1") is None          # plan-id binding is ignored outside synthetic registries


def test_Q6_the_shipped_registry_approves_nothing():
    from ai_service.src.agentic.models.recovery_evidence import DEFAULT_PATH, RecoveryEvidenceRegistry
    reg = RecoveryEvidenceRegistry.from_file(DEFAULT_PATH)
    assert (reg.approved_count, reg.synthetic) == (0, False)
    bound = plan(7)
    assert check_medical_recovery(trip(), bound, reg).outcome is INCOMPLETE


# ---------------------------------------------------------------------------
# Mode isolation (review 2026-11-25): synthetic evidence only in demo mode,
# never in production; live mode loads the reviewed file
# ---------------------------------------------------------------------------

@pytest.fixture
def fresh_registry():
    from ai_service.src.agentic.models import recovery_evidence
    from recovery_evidence_support import evidence_registry_for_tests
    recovery_evidence.set_registry(None)
    yield recovery_evidence
    recovery_evidence.set_registry(evidence_registry_for_tests())


def test_ISO1_live_mode_loads_the_reviewed_file_not_synthetic(fresh_registry, monkeypatch):
    monkeypatch.delenv("GOCARE_DEMO_MODE", raising=False)
    monkeypatch.delenv(fresh_registry.PATH_ENV, raising=False)
    reg = fresh_registry.get_registry()
    assert reg.synthetic is False and reg.approved_count == 0
    assert reg.lookup(None, "demo-med-1") is None


def test_ISO2_demo_mode_uses_the_labelled_synthetic_registry(fresh_registry, monkeypatch):
    monkeypatch.setenv("GOCARE_DEMO_MODE", "1")
    monkeypatch.setenv("GOCARE_ENV", "dev")
    monkeypatch.delenv("ENV", raising=False)
    reg = fresh_registry.get_registry()
    assert reg.synthetic is True
    assert reg.lookup(None, "demo-med-1").evidence_id.startswith("DEMO-SYNTHETIC-")


@pytest.mark.parametrize("var", ["GOCARE_ENV", "ENV"])
def test_ISO3_demo_evidence_is_refused_in_production(fresh_registry, monkeypatch, var):
    from ai_service.src.agentic.demo.scripted_agents import DemoModeError
    monkeypatch.setenv("GOCARE_DEMO_MODE", "1")
    monkeypatch.delenv("GOCARE_ENV", raising=False)
    monkeypatch.delenv("ENV", raising=False)
    monkeypatch.setenv(var, "prod")
    with pytest.raises(DemoModeError):
        fresh_registry.get_registry()
