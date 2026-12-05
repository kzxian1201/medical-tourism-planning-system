"""MOH Hospital Beds 2024 restricted-promotion readiness (OD-DATA-01, 2026-12-05). Real governance throughout: no test
here uses the `kb_rights_gate_neutral` fixture. No network, no credential, no write to the runtime KB or register.

Where an "approved" MOH record is needed, the approval is a TEST FIXTURE applied to a deep copy and stored only in a
pytest temporary database: the candidate package itself carries no approval (asserted below).

What runs for real: data_governance (contract, promotion gate, use restriction), the medical_knowledge_base tool over
temporary SQLite KBs (keyword and BM25), the medical catalogue, the IC-2 KB evidence reader, the budget seed reader,
and the main LangGraph graph with the real medical agent (only the planner MODEL is scripted).
"""
from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage

from ai_service.evaluation.final_evidence_consolidation_2026_12_05.data import build_live_candidate as v1
from ai_service.evaluation.moh_beds_restricted_readiness_2026_12_05 import build_restricted_candidate as cand
from ai_service.src.agentic.config import AppConfig
from ai_service.src.agentic.policies import data_governance as dg
from ai_service.src.agentic.policies import intent_sovereignty
from ai_service.src.agentic.tools import calculate_budget_tool, medical_catalogue
from ai_service.src.agentic.tools import kb_retrieval as kr
from ai_service.src.agentic.tools import medical_knowledge_base_tool as kbt
from ai_service.test.agentic.governance_fixtures import promoted_provenance
from test_graph_flow import CONFIG, run, start_dated  # noqa: F401  (fixtures)
from test_planner_retrieval_runtime_path import (  # noqa: F401  (fixtures)
    agents, kb_call, plan_message, real_planner, tool_messages_seen, trace)

TODAY = date(2026, 12, 5)
REGISTER_SHA256 = "f2190ff28abf2471715a8fb89b902e2227fadb9c2275cb5a533fc89a652be6ff"
TEST_APPROVAL = {"approved_by": "test-owner", "approved_on": "2026-12-05", "method": "owner_approval",
                 "evidence_ref": "TEST-FIXTURE-APPROVAL (synthetic; not an owner decision)"}


@pytest.fixture(scope="module")
def package():
    return cand.build(TODAY)


def _approved(record):
    rec = copy.deepcopy(record)
    rec["provenance"]["promotion"]["approval"] = dict(TEST_APPROVAL)
    return rec


def _prov(package, i=0, **contract_changes):
    prov = copy.deepcopy(_approved(package["records"][i])["provenance"])
    for key, value in contract_changes.items():
        if value is KeyError:
            prov[dg.DATA_CONTRACT_KEY].pop(key)
        else:
            prov[dg.DATA_CONTRACT_KEY][key] = value
    return prov


# ================================================================== candidate and promotion gate
def test_all_68_original_records_remain_identifiable_with_unchanged_values_and_hashes(package):
    source = json.loads(v1.OUT.read_text(encoding="utf-8"))
    assert hashlib.sha256(v1.OUT.read_bytes()).hexdigest() == cand.SOURCE_PACKAGE_SHA256       # evidence untouched
    assert package["record_count"] == 68 == len(source["records"])
    assert [r["record_id"] for r in package["records"]] == [r["record_id"] for r in source["records"]]
    assert [r["beds"] for r in package["records"]] == [r["beds"] for r in source["records"]]
    assert [r["date"] for r in package["records"]] == [r["date"] for r in source["records"]]   # not rewritten
    assert package["source"]["raw_sha256_frozen"] == package["source"]["raw_sha256_recheck"] == cand.RAW_SHA256
    assert hashlib.sha256((v1.SLICE / "raw/hospital_beds.csv").read_bytes()).hexdigest() == cand.RAW_SHA256
    for new, old in zip(package["records"], source["records"]):
        assert new["provenance"]["source_url"] == old["provenance"]["source_url"]
        assert new["provenance"]["promotion"]["origin"] == old["provenance"]["promotion"]["origin"]
        assert new["provenance"]["promotion"]["audit_history"][:2] == old["provenance"]["promotion"]["audit_history"]


def test_contract_is_complete_on_every_record_and_package_needs_only_owner_approval(package):
    assert package["gate_summary"] == {"LIVE_APPROVED": 0, "failing_only_approval_evidence": 68,
                                       "contract_violations": 0}
    for rec in package["records"]:
        c = rec["provenance"][dg.DATA_CONTRACT_KEY]
        assert (c["record_kind"], c["granularity"], c["is_provider_level"]) == \
            ("aggregate_capacity", "aggregate_jurisdiction", False)
        assert (c["data_as_of"], c["reporting_basis"], c["licence"]) == ("2024", "as_at_2024-12-31", "CC BY 4.0")
        assert c["raw_sha256"] == cand.RAW_SHA256 and c["attribution"].startswith("Source: Ministry of Health Malaysia")
        assert rec["provenance"]["promotion"]["approval"] == {}                     # no approval was created
        assert rec["gate"] == {"disposition": dg.QUARANTINED_PENDING_RIGHTS, "failed_checks": ["approval_evidence"],
                               "contract_violations": []}


def test_stored_readiness_package_matches_a_rebuild_and_carries_no_approval():
    stored = json.loads(cand.OUT.read_text(encoding="utf-8"))
    assert stored == json.loads(json.dumps(cand.build(date.fromisoformat(stored["built_on"]))))
    assert all(r["provenance"]["promotion"]["approval"] == {} for r in stored["records"])
    assert stored["gate_summary"]["LIVE_APPROVED"] == 0


@pytest.mark.parametrize("field, value", [
    ("source_url", KeyError), ("source_url", "internal://beds"),
    ("licence", KeyError), ("licence", "CC BY-NC 4.0"),
    ("attribution", KeyError), ("attribution", "  "),
    ("raw_sha256", KeyError), ("raw_sha256", "abc123"),
    ("record_kind", KeyError), ("record_kind", "hospital"),
    ("granularity", KeyError), ("granularity", "facility"),
    ("is_provider_level", KeyError), ("is_provider_level", True), ("is_provider_level", "false"),
    ("data_as_of", KeyError), ("data_as_of", "current"),
    ("reporting_basis", KeyError), ("reporting_basis", "as_at_2025-12-31"), ("reporting_basis", "as_at_2024-02-30"),
    ("reporting_basis", "latest"),
    ("allowed_claims", []), ("forbidden_claims", KeyError),
    ("forbidden_uses", ["price", "appointment"]),            # must forbid every REQUIRED_FORBIDDEN_USES item
])
def test_malformed_or_missing_contract_metadata_is_rejected_even_with_owner_approval(package, field, value):
    prov = _prov(package, **{field: value})
    disposition, failed = dg.promotion_gate(prov, package["records"][0]["record_id"], TODAY)
    assert disposition == dg.QUARANTINED_PENDING_RIGHTS and failed == (dg.AGGREGATE_CONTRACT_CHECK,)
    assert field in dg.aggregate_contract_violations(prov[dg.DATA_CONTRACT_KEY])


def test_dropping_the_whole_contract_does_not_turn_the_record_into_provider_evidence(package):
    prov = _prov(package)
    prov.pop(dg.DATA_CONTRACT_KEY)
    assert dg.is_aggregate_record("hospital", prov)                     # known aggregate source still identifies it
    assert dg.promotion_gate(prov, package["records"][0]["record_id"], TODAY)[1] == (dg.AGGREGATE_CONTRACT_CHECK,)


@pytest.mark.parametrize("change, failed", [
    ({"source_url": ""}, "publisher_evidence"),
    ({"rights_status": "publicly_accessible"}, "usage_and_redistribution_rights"),
])
def test_the_existing_provenance_checks_still_apply_to_aggregate_records(package, change, failed):
    prov = {**_prov(package), **change}
    assert failed in dg.promotion_gate(prov, package["records"][0]["record_id"], TODAY)[1]


@pytest.mark.parametrize("approval", [
    {},                                                                                         # missing
    {**TEST_APPROVAL, "method": "llm_review"},
    {**TEST_APPROVAL, "approved_by": "Gemini data governance reviewer"},                        # LLM as approver
    {**TEST_APPROVAL, "approved_by": "claude-code"},
    {**TEST_APPROVAL, "approved_by": "ci pipeline"},
    {**TEST_APPROVAL, "method": "human_review"},             # aggregate records: the OWNER approves, not any human
    {**TEST_APPROVAL, "evidence_ref": ""},
    {**TEST_APPROVAL, "approved_on": "yesterday"},
])
def test_owner_approval_is_required_and_no_llm_or_automated_approval_is_accepted(package, approval):
    prov = _prov(package)
    prov["promotion"]["approval"] = approval
    assert dg.promotion_gate(prov, package["records"][0]["record_id"], TODAY) == \
        (dg.QUARANTINED_PENDING_RIGHTS, ("approval_evidence",))


def test_a_synthetic_owner_approval_fixture_is_the_only_missing_step(package):
    for rec in package["records"]:
        assert dg.promotion_gate(_approved(rec)["provenance"], rec["record_id"], TODAY) == (dg.LIVE_APPROVED, ())
    assert all(r["provenance"]["promotion"]["approval"] == {} for r in package["records"])     # copies only


def test_non_aggregate_records_keep_their_governance_meaning():
    assert dg.promotion_gate(promoted_provenance("h", TODAY), "h", TODAY) == (dg.LIVE_APPROVED, ())
    human = promoted_provenance("h", TODAY, promotion={"approval": {"approved_by": "test-owner", "approved_on":
                                "2026-12-01", "method": "human_review", "evidence_ref": "x"}})
    assert dg.promotion_gate(human, "h", TODAY) == (dg.LIVE_APPROVED, ())          # human_review still valid here
    assert not dg.is_aggregate_record("hospital", promoted_provenance("h"))
    assert dg.exclusion_reason("hospital", "h", "Neutral Hospital", promoted_provenance("h")) is None


def test_lifecycle_disposition_and_use_restriction_are_separate(package):
    rec = _approved(package["records"][0])
    eid, prov = rec["record_id"], rec["provenance"]
    assert dg.runtime_disposition(dg.AGGREGATE_CATEGORY, eid, "x", prov) == dg.LIVE_APPROVED
    assert dg.exclusion_reason(dg.AGGREGATE_CATEGORY, eid, "x", prov) == dg.AGGREGATE_NOT_PROVIDER_EVIDENCE
    assert dg.exclusion_reason("hospital", eid, "x", prov) == dg.AGGREGATE_NOT_PROVIDER_EVIDENCE
    assert dg.exclusion_reason(dg.AGGREGATE_CATEGORY, eid, "x", prov, dg.MACRO_STATISTICS) is None
    unapproved = package["records"][0]["provenance"]
    assert dg.exclusion_reason(dg.AGGREGATE_CATEGORY, eid, "x", unapproved, dg.MACRO_STATISTICS) \
        == dg.RIGHTS_NOT_ESTABLISHED                                       # today: not live for any purpose


# ================================================================== retrieval and planner isolation
NEUTRAL_HOSPITAL = ("hosp_test_sel", "Synthbrook Hospital Selangor",
                    {"city": "Shah Alam", "state": "Selangor", "beds": 300, "key_specializations": ["Orthopaedics"]})
NEUTRAL_TREATMENT = ("tr_test_knee", "Knee Replacement Surgery",
                     {"description": "Knee replacement in Selangor", "estimated_cost_usd_range": "3000-6000"})


def _kb(path: Path, package, *, approve=True, categories=(dg.AGGREGATE_CATEGORY, "hospital", "treatment")) -> Path:
    """Temporary KB: MOH rows (test-approved copies) in each given category, plus fictional promoted records."""
    path.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path / "medical_knowledge.db")) as con, con:
        con.execute("CREATE TABLE knowledge_entities (entity_id TEXT PRIMARY KEY, category TEXT, name TEXT, "
                    "full_json TEXT, last_updated TEXT)")
        for category in categories:
            for rec in package["records"]:
                payload = cand.kb_payload(_approved(rec) if approve else rec)
                eid = payload["entity_id"] if category == dg.AGGREGATE_CATEGORY else f"{payload['entity_id']}@{category}"
                if category != dg.AGGREGATE_CATEGORY:
                    payload["provenance"] = copy.deepcopy(payload["provenance"])
                    payload["provenance"]["promotion"]["entity_id"] = eid
                payload.update(entity_id=eid, category=category)
                con.execute("INSERT INTO knowledge_entities VALUES (?,?,?,?,?)",
                            (eid, category, payload["name"], json.dumps(payload), "2024-12-31"))
        for category, (eid, name, data) in (("hospital", NEUTRAL_HOSPITAL), ("treatment", NEUTRAL_TREATMENT)):
            payload = {"entity_id": eid, "category": category, "name": name, "data": data,
                       "provenance": promoted_provenance(eid)}
            con.execute("INSERT INTO knowledge_entities VALUES (?,?,?,?,?)",
                        (eid, category, name, json.dumps(payload), "2026-11-30"))
    return path


def _tool(kb_dir, strategy=kr.BM25, enabled=False):
    config = AppConfig.from_env()
    config.storage.db_dir = kb_dir
    config.kb_retrieval = strategy
    config.kb_trace = kr.TRACE_OFF
    return kbt.create_medical_knowledge_base_tool(config, allow_aggregate_statistics=enabled)


def _ask(tool, category, query):
    return asyncio.run(tool.ainvoke({"category": category, "query": query}))


def _moh(ids):
    return [i for i in ids if str(i).startswith("moh-beds-")]


@pytest.fixture(scope="module")
def kb_dir(tmp_path_factory, package):
    return _kb(tmp_path_factory.mktemp("moh_kb"), package)


@pytest.mark.parametrize("strategy", (kr.BM25, kr.KEYWORD))
@pytest.mark.parametrize("query", ("Selangor", "hospital beds Selangor", "Malaysia", "beds"))
def test_hospital_discovery_never_returns_aggregate_records_even_when_approved(kb_dir, strategy, query):
    for enabled in (False, True):                       # enabling macro statistics changes nothing for hospitals
        out = _ask(_tool(kb_dir, strategy, enabled), "hospital", query)
        assert not _moh(r["_entity_id"] for r in out.results)
        assert out.excluded_aggregate == 68 and out.purpose == dg.PROVIDER_EVIDENCE
        assert not _moh(out.withheld_by_governance)
    out = _ask(_tool(kb_dir, strategy), "hospital", "Selangor")
    assert [r["_entity_id"] for r in out.results] == ["hosp_test_sel"]          # a real provider record still works


@pytest.mark.parametrize("query", ("knee replacement Selangor", "knee replacement price", "Knee Replacement Surgery"))
def test_treatment_and_price_lookups_never_use_aggregate_records(kb_dir, query):
    out = _ask(_tool(kb_dir, enabled=True), "treatment", query)
    assert not _moh(r["_entity_id"] for r in out.results) and out.excluded_aggregate == 68


def test_aggregate_category_is_refused_to_components_that_do_not_opt_in(kb_dir):
    out = _ask(_tool(kb_dir), dg.AGGREGATE_CATEGORY, "number of hospital beds Selangor")
    assert out.results == [] and out.status.value == "partial" and out.message == kbt.AGGREGATE_NOT_ENABLED_MESSAGE
    assert dg.AGGREGATE_CATEGORY not in kbt.SUPPORTED_CATEGORIES                  # never advertised to planners


@pytest.mark.parametrize("query, use", [
    ("cost of a hospital bed in Selangor", "price"),
    ("price per bed night Kuala Lumpur", "price"),
    ("book a hospital bed appointment Selangor", "appointment"),
    ("hospital beds available now in Selangor", "current_availability"),
    ("current bed availability Penang", "current_availability"),
    ("beds for knee surgery Selangor", "treatment_capability"),
    ("which hospital has the most beds", "provider_identity"),
    ("KPJ beds Johor", "provider_identity"),
    ("Selangor", "not_a_statistics_query"),
    # 2026-12-05 closure (D3): paraphrases and unclassifiable queries fail closed
    ("how full are Selangor's beds", "not_a_statistics_query"),
    ("how full are Selangor's beds in 2024", "unclassified_query"),
    ("how busy are Selangor hospital beds 2024", "unclassified_query"),
    ("is there room for me at Selangor beds 2024", "unclassified_query"),
    ("are there beds in Selangor 2024", "unclassified_query"),
    ("do you have beds in Selangor 2024", "unclassified_query"),
    ("does Selangor have beds free in 2024", "current_availability"),
    ("beds shortage Johor 2024", "unclassified_query"),
    ("Prince Court Medical Centre number of beds", "unclassified_query"),
    ("Sunway number of beds Selangor", "unclassified_query"),
    ("Selangor beds", "not_a_statistics_query"),                     # no statistics marker: could be availability
    ("number of hospitals in Selangor", "not_a_statistics_query"),   # not about beds
    ("number of beds Selangor 2026", "unsupported_period"),
    ("berapa katil di Selangor 2024", "not_a_statistics_query"),
    ("?", "not_a_statistics_query"),              # no words (an empty or blank string is refused by the schema)
])
def test_price_appointment_availability_and_capability_queries_are_refused_by_the_macro_path(kb_dir, query, use):
    assert dg.macro_statistics_query(query) == (False, use)
    out = _ask(_tool(kb_dir, enabled=True), dg.AGGREGATE_CATEGORY, query)
    assert out.results == [] and out.status.value == "partial"


@pytest.mark.parametrize("query", [
    "number of beds in Selangor", "total hospital beds Malaysia 2024", "how many public sector beds in Sabah",
    "Selangor beds 2024", "breakdown of beds by hospital type in W.P. Kuala Lumpur 2024",
    "historical bed capacity Pulau Pinang", "number of beds in non moh hospitals in Perlis",
    "national bed statistics 2024", "beds reported for special medical institutions in Kelantan",
    "How many public sector hospital beds did Selangor have at the end of 2024?"])    # RAG eval FAC-01 wording
def test_historical_national_and_state_bed_count_queries_are_admitted(query):
    assert dg.macro_statistics_query(query) == (True, None)


@pytest.mark.parametrize("strategy", (kr.BM25, kr.KEYWORD))
def test_historical_macro_statistics_query_retrieves_aggregate_records_with_attribution(kb_dir, strategy):
    out = _ask(_tool(kb_dir, strategy, enabled=True), dg.AGGREGATE_CATEGORY, "Selangor beds 2024")
    ids = [r["_entity_id"] for r in out.results]
    assert ids and all(i.startswith("moh-beds-2024-selangor-") for i in ids), ids
    assert out.purpose == dg.MACRO_STATISTICS and out.message.startswith(kbt.AGGREGATE_RESULTS_NOTE)
    for r in out.results:
        ctx = r["_aggregate_context"]
        assert (ctx["data_as_of"], ctx["reporting_basis"], ctx["licence"]) == ("2024", "as_at_2024-12-31", "CC BY 4.0")
        assert ctx["is_provider_level"] is False and ctx["source_url"].startswith("https://storage.data.gov.my/")
        assert ctx["attribution"] in r["_summary"] and "Historical aggregate public-sector statistic (2024" in r["_summary"]
        assert "as at 31 December 2024" in r["_summary"] and "not current bed availability" in r["_summary"]
        assert r["provenance"]["source_url"] == "https://data.gov.my/data-catalogue/hospital_beds"


def test_a_source_reported_zero_stays_zero_not_missing(kb_dir):
    out = _ask(_tool(kb_dir, kr.KEYWORD, enabled=True), dg.AGGREGATE_CATEGORY, "beds Perlis hospital_non_moh 2024")
    [r] = out.results
    assert r["_entity_id"] == "moh-beds-2024-perlis-hospital_non_moh" and r["beds"] == 0
    assert "reports 0 public-sector beds" in r["_summary"] and "no figure" not in r["_summary"]


def test_unapproved_candidates_are_not_retrievable_for_any_purpose(tmp_path, package):
    kb = _kb(tmp_path / "kb", package, approve=False)
    out = _ask(_tool(kb, enabled=True), dg.AGGREGATE_CATEGORY, "Selangor beds 2024")
    assert out.results == [] and len(out.withheld_by_governance) == 68
    assert not _moh(r["_entity_id"] for r in _ask(_tool(kb, enabled=True), "hospital", "beds").results)


def test_a_provider_record_placed_in_the_aggregate_category_is_not_served_as_statistics(tmp_path, package):
    kb = _kb(tmp_path / "kb", package, categories=())
    with closing(sqlite3.connect(kb / "medical_knowledge.db")) as con, con:
        payload = {"entity_id": "h_mis", "category": dg.AGGREGATE_CATEGORY, "name": "Synthbrook beds Selangor",
                   "data": {"beds": 10}, "provenance": promoted_provenance("h_mis")}
        con.execute("INSERT INTO knowledge_entities VALUES (?,?,?,?,?)",
                    ("h_mis", dg.AGGREGATE_CATEGORY, payload["name"], json.dumps(payload), None))
    out = _ask(_tool(kb, enabled=True), dg.AGGREGATE_CATEGORY, "Selangor beds 2024")
    assert out.results == [] and out.withheld_by_governance == ["h_mis"]       # no contract: not statistics


def test_catalogue_ic2_evidence_and_budget_seed_readers_exclude_aggregate_records(kb_dir):
    config = AppConfig.from_env()
    config.storage.db_dir = kb_dir
    catalogue = medical_catalogue.load_catalogue(config)
    names = [ref.entity_id for entries in catalogue.entries.values() for _, ref in entries]
    assert names == ["hosp_test_sel", "tr_test_knee"]
    assert list(intent_sovereignty.hospital_places(kb_dir)) == ["hosp_test_sel"]
    assert not _moh(eid for eid, _, _ in intent_sovereignty._kb_rows(kb_dir, "treatment"))
    seed = calculate_budget_tool._treatment_seed(config, "Knee Replacement Surgery")
    assert seed is None or seed.name == "Knee Replacement Surgery"


PLAN = {"id": "p1", "treatment_name": "Knee Replacement Surgery", "clinic_name": "Synthbrook Hospital Selangor",
        "clinic_location": "Selangor", "estimated_cost": {"min": 3000, "max": 3000, "currency": "USD"},
        "required_recovery_days": 7}


@pytest.mark.asyncio
async def test_planner_never_receives_aggregate_records_as_hospital_or_treatment_evidence(real_planner, tmp_path,
                                                                                           trace, package):
    kb = _kb(tmp_path / "kb", package)
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "hospital", "hospital beds Selangor"),
                                                          kb_call(2, "treatment", "knee replacement Selangor"),
                                                          kb_call(3, dg.AGGREGATE_CATEGORY, "Selangor beds")]),
                        plan_message(PLAN)], kb, strategy="bm25")
    await run(app, start_dated("I need a knee replacement in Selangor"))
    seen = tool_messages_seen()
    assert len(seen) == 3 and not any("moh-beds-" in m.content for m in seen)
    by_call = {m.tool_call_id: m.content for m in seen}                  # tool calls run concurrently
    assert kbt.AGGREGATE_NOT_ENABLED_MESSAGE in by_call["kb-3"]          # the planner tool does not opt in
    assert sorted(t["category"] for t in trace) == sorted(["hospital", "treatment", dg.AGGREGATE_CATEGORY])
    assert not any(_moh(t["result_ids"]) for t in trace)
    option = (await app.aget_state(CONFIG)).values["medical_plan_options"][0]
    assert option.catalogue_match.hospital.entity_id == "hosp_test_sel"          # never an aggregate record


# ================================================================== existing governance regression
def test_kpj_gleneagles_doctor_and_staged_rules_are_unchanged(package):
    contract = package["records"][0]["provenance"][dg.DATA_CONTRACT_KEY]
    kpj = promoted_provenance("hosp_my_joh_02", data_contract=contract)
    assert dg.exclusion_reason("hospital", "hosp_my_joh_02", "x", kpj, dg.MACRO_STATISTICS) == dg.PROHIBITED_SOURCE
    assert dg.exclusion_reason("hospital", "n", "KPJ Damansara Specialist Hospital") == dg.PROHIBITED_SOURCE
    assert dg.exclusion_reason("hospital", "hosp_my_kl_02", "x", promoted_provenance("hosp_my_kl_02")) \
        == dg.RESTRICTED_RIGHTS_NOT_ESTABLISHED
    assert dg.GLENEAGLES_ENTITY_IDS == ("hosp_my_kl_02", "hosp_my_pen_02", "hosp_my_joh_01")
    assert dg.exclusion_reason("doctor", "d", "Dr. X", promoted_provenance("d"), dg.MACRO_STATISTICS) \
        == dg.PERSONAL_DATA_UNKNOWN_ORIGIN
    assert dg.exclusion_reason("hospital", "h", "Neutral", {"is_mock_data": True}) == dg.STAGED_EVALUATION_ONLY_REASON
    assert dg.REASONS == (dg.PROHIBITED_SOURCE, dg.PERSONAL_DATA_UNKNOWN_ORIGIN, dg.RESTRICTED_RIGHTS_NOT_ESTABLISHED,
                          dg.RIGHTS_NOT_ESTABLISHED, dg.STAGED_EVALUATION_ONLY_REASON)


def test_runtime_register_and_live_kb_are_unchanged_and_hold_no_moh_record():
    assert hashlib.sha256(dg.REGISTER_PATH.read_bytes()).hexdigest() == REGISTER_SHA256
    register = json.loads(dg.REGISTER_PATH.read_text(encoding="utf-8"))
    assert register["lifecycle"]["live_approved_records"] == 0
    assert not any(str(r.get("entity_id")).startswith("moh-beds-") for r in register["records"])
    kb = Path(dg.__file__).resolve().parents[2] / "db" / "medical_knowledge.db"
    if kb.exists():
        with closing(sqlite3.connect(f"file:{kb.as_posix()}?mode=ro", uri=True)) as con:
            assert con.execute("SELECT count(*) FROM knowledge_entities WHERE entity_id LIKE 'moh-beds-%' "
                               "OR category = ?", (dg.AGGREGATE_CATEGORY,)).fetchone() == (0,)


# ================================================================== output safety
def test_summaries_say_historical_aggregate_and_never_imply_capability_or_availability(package):
    for rec in package["records"]:
        payload = cand.kb_payload(rec)
        text = dg.aggregate_statistic_summary(payload["data"], payload["provenance"])
        assert "Historical aggregate public-sector statistic (2024, as at 31 December 2024)" in text
        assert "not a hospital" in text and "not current bed availability" in text
        assert "not a treatment or surgical capability" in text and "not a price or appointment" in text
        assert "licensed CC BY 4.0" in text and "Ministry of Health Malaysia" in text
        assert dg.guard_output(text) == (text, 0, 0)                     # names no excluded provider
        for implied in ("available now", "currently available", "can perform", "accepts international"):
            assert implied not in text.casefold()


# ================================================================== 2026-12-05 closure: defects D1, D2, D4 and readers
@pytest.mark.parametrize("contract, aggregate, gate", [
    (None, False, ()),                                                           # no contract: ordinary record
    ({"record_kind": "provider_profile", "is_provider_level": True}, False, ()),
    ({"record_kind": "provider_profile"}, False, (dg.AGGREGATE_CONTRACT_CHECK,)),  # ambiguous: not aggregate, blocked
    ({}, False, (dg.AGGREGATE_CONTRACT_CHECK,)),
    ("corrupted", False, (dg.AGGREGATE_CONTRACT_CHECK,)),
    ({"is_provider_level": False}, True, (dg.AGGREGATE_CONTRACT_CHECK,)),       # explicit aggregate marker
    ({"granularity": "aggregate_jurisdiction"}, True, (dg.AGGREGATE_CONTRACT_CHECK,)),
])
def test_d1_aggregate_detection_is_explicit_and_ambiguous_contracts_fail_closed(contract, aggregate, gate):
    prov = promoted_provenance("h", TODAY) if contract is None else         promoted_provenance("h", TODAY, data_contract=contract)
    assert dg.is_aggregate_record("hospital", prov) is aggregate
    assert dg.promotion_gate(prov, "h", TODAY)[1] == gate
    expected = None if not gate else dg.RIGHTS_NOT_ESTABLISHED
    assert dg.exclusion_reason("hospital", "h", "Neutral Hospital", prov) == expected


@pytest.mark.parametrize("corrupt", [
    lambda p: p.pop(dg.DATA_CONTRACT_KEY),
    lambda p: p.__setitem__(dg.DATA_CONTRACT_KEY, "corrupted"),
    lambda p: p.__setitem__(dg.DATA_CONTRACT_KEY, {"record_kind": "provider_profile", "is_provider_level": True}),
    lambda p: p.__setitem__(dg.DATA_CONTRACT_KEY, {}),
])
def test_d1_corrupting_moh_metadata_never_yields_provider_evidence(package, corrupt):
    rec = _approved(package["records"][0])
    prov = rec["provenance"]
    corrupt(prov)
    assert dg.is_aggregate_record("hospital", prov)                              # known source still identifies it
    assert dg.AGGREGATE_CONTRACT_CHECK in dg.promotion_gate(prov, rec["record_id"], TODAY)[1]
    for purpose in (dg.PROVIDER_EVIDENCE, dg.MACRO_STATISTICS):
        assert dg.exclusion_reason("hospital", rec["record_id"], "x", prov, purpose) is not None


@pytest.mark.parametrize("purpose", ["bogus", "", None, "PROVIDER_EVIDENCE", "macro"])
def test_d2_unknown_purposes_exclude_every_record(package, purpose):
    assert dg.exclusion_reason("hospital", "h", "Neutral Hospital", promoted_provenance("h"), purpose)         == dg.UNKNOWN_PURPOSE
    rec = _approved(package["records"][0])
    assert dg.exclusion_reason(dg.AGGREGATE_CATEGORY, rec["record_id"], "x", rec["provenance"], purpose)         == dg.UNKNOWN_PURPOSE


def test_d4_reporting_basis_text_does_not_depend_on_the_locale(package, monkeypatch):
    import datetime as _dt

    class _Day(_dt.date):
        def strftime(self, fmt):                                  # a non-English locale would change %B
            return "Disember"
    monkeypatch.setattr(dg, "date", _Day)
    payload = cand.kb_payload(package["records"][0])
    assert "as at 31 December 2024" in dg.aggregate_statistic_summary(payload["data"], payload["provenance"])


def test_travel_accommodation_reader_excludes_aggregate_records(tmp_path, package):
    kb = _kb(tmp_path / "kb", package, categories=("accommodation",))
    assert not _moh(eid for eid, _, _ in intent_sovereignty._kb_rows(kb, "accommodation"))
    out = _ask(_tool(kb, enabled=True), "accommodation", "number of beds Selangor 2024")
    assert out.results == [] and out.excluded_aggregate == 68


def test_ordinary_hospital_and_treatment_retrieval_is_unchanged(kb_dir):
    for strategy in (kr.BM25, kr.KEYWORD):
        assert [r["_entity_id"] for r in _ask(_tool(kb_dir, strategy), "hospital", "Selangor").results]             == ["hosp_test_sel"]
        assert [r["_entity_id"] for r in _ask(_tool(kb_dir, strategy), "treatment",
                                               "Knee Replacement Surgery").results] == ["tr_test_knee"]
