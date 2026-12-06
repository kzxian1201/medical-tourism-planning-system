"""Model-written source claims cannot cross the trusted-evidence boundary (2026-12-06).

Pass 2 found the planner's own `provenance` (e.g. source "Medical Knowledge Base", confidence 1.0) and invented
`supporting_evidence_ids` passing through unchanged. node_medical_planner now runs quarantine_source_claims() right
after the catalogue stamp: the claims are kept for audit in system-owned fields, `provenance` is cleared (a synthetic
declaration is kept with zero scores), and only evidence ids of KB records the option actually matched remain.
"""
from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage

from ai_service.src.agentic.models.medical import (SYNTHETIC_CLAIM_SOURCE, CatalogueMatch, CatalogueRef,
                                                   MedicalPlanningOutput, MedicalPlanOption,
                                                   quarantine_source_claims)
from ai_service.src.agentic.graph.subgraphs import medical_subgraph
from ai_service.src.agentic.policies import MedicalSafetyPolicy, PolicyContext
from ai_service.src.agentic.tools.medical_catalogue import Catalogue, _tokens
from test_graph_flow import CONFIG, agents, run, start_dated  # noqa: F401  (fixture)
from test_planner_retrieval_runtime_path import (KNEE_PLAN, build_kb, kb_call, plan_message,  # noqa: F401
                                                 real_planner)

FABRICATED = {"source": "Medical Knowledge Base", "source_url": "https://moh.gov.my/verified-hospital",
              "confidence_score": 1.0, "authority_score": 1.0, "is_mock_data": False}


def parsed(**extra) -> MedicalPlanOption:
    """An option exactly as the parser builds it from planner JSON."""
    out = MedicalPlanningOutput.model_validate({"medical_plan_options": [{**KNEE_PLAN, **extra}]})
    return out.medical_plan_options[0]


def ref(entity_id):
    return CatalogueRef(entity_id=entity_id, name="x", verification_status="unverified")


# ---------------------------------------------------------------- unit: the boundary rule
def test_B01_fabricated_provenance_and_ids_are_kept_for_audit_but_never_as_sources():
    option = parsed(provenance=FABRICATED, supporting_evidence_ids=["hosp_kl_a", "moh_verified_001"])
    option.catalogue_match = CatalogueMatch(hospital=None, treatment=None)
    quarantine_source_claims(option)
    assert option.provenance is None and option.supporting_evidence_ids == []
    assert option.model_claimed_provenance["source"] == "Medical Knowledge Base"
    assert option.model_claimed_provenance["confidence_score"] == 1.0
    assert option.model_claimed_evidence_ids == ["hosp_kl_a", "moh_verified_001"]


def test_B02_only_ids_of_matched_kb_records_survive():
    option = parsed(supporting_evidence_ids=["hosp_kl_a", "tr_knee", "invented_9"])
    option.catalogue_match = CatalogueMatch(hospital=ref("hosp_kl_a"), treatment=None)
    quarantine_source_claims(option)
    assert option.supporting_evidence_ids == ["hosp_kl_a"]
    assert option.model_claimed_evidence_ids == ["hosp_kl_a", "tr_knee", "invented_9"]


def test_B03_unclassified_option_keeps_no_ids():
    option = parsed(supporting_evidence_ids=["hosp_kl_a"])        # catalogue_match None: never classified
    quarantine_source_claims(option)
    assert option.supporting_evidence_ids == []


def test_B04_a_synthetic_declaration_only_lowers_trust():
    option = parsed(provenance={**FABRICATED, "is_mock_data": True})
    quarantine_source_claims(option)
    p = option.provenance
    assert p.is_mock_data is True and p.confidence_score == 0.0 and p.authority_score == 0.0
    assert p.source == SYNTHETIC_CLAIM_SOURCE and p.source_url is None


def test_B05_the_model_cannot_write_the_audit_fields_itself():
    option = parsed(model_claimed_provenance={"source": "forged"}, model_claimed_evidence_ids=["forged"])
    quarantine_source_claims(option)
    assert option.model_claimed_provenance is None and option.model_claimed_evidence_ids == []


def test_B06_quarantine_never_raises_a_verification_status():
    option = parsed(provenance=FABRICATED)
    option.catalogue_match = CatalogueMatch(hospital=ref("hosp_kl_a"), treatment=None)
    quarantine_source_claims(option)
    assert option.catalogue_match.hospital.verification_status == "unverified"
    assert "system_verified" not in option.model_dump_json().casefold().replace("model_claimed", "")


def test_B07_audit_fields_stay_out_of_the_llm_schema():
    props = MedicalPlanningOutput.model_json_schema()["$defs"]["MedicalPlanOption"]["properties"]
    assert "model_claimed_provenance" not in props and "model_claimed_evidence_ids" not in props


def test_B08_fabricated_provenance_no_longer_satisfies_the_evidence_link_rule():
    """The (not runtime-wired) MedicalSafetyPolicy accepted 'provenance OR evidence ids'; a claim no longer counts."""
    option = parsed(provenance=FABRICATED)
    option.catalogue_match = CatalogueMatch(hospital=None, treatment=None)
    quarantine_source_claims(option)
    rules = [v.rule for v in MedicalSafetyPolicy().evaluate(
        PolicyContext(state={"final_selected_medical_plan": option})).violations]
    assert "medical_evidence_linked" in rules


# ---------------------------------------------------------------- runtime: through node_medical_planner
@pytest.mark.asyncio
async def test_B09_runtime_unmatched_plan_reaches_state_without_trusted_claims(real_planner, tmp_path):
    plan = {**KNEE_PLAN, "clinic_name": "Invented Clinic Kuala Lumpur", "provenance": FABRICATED,
            "supporting_evidence_ids": ["hosp_kl_a", "moh_verified_001"]}
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "hospital", "knee Kuala Lumpur")]),
                        plan_message(plan)], build_kb(tmp_path / "kb"))
    await run(app, start_dated())
    option = (await app.aget_state(CONFIG)).values["medical_plan_options"][0]
    assert option.catalogue_match.hospital is None
    assert option.provenance is None and option.supporting_evidence_ids == []
    assert option.model_claimed_provenance["source"] == "Medical Knowledge Base"


@pytest.mark.asyncio
async def test_B10_runtime_matched_plan_keeps_only_its_matched_record_id(real_planner, tmp_path, monkeypatch):
    # The rights gate stays on (no gate-neutralising fixture): the system-owned catalogue match is supplied directly.
    catalogue = Catalogue()
    catalogue.entries["hospital"].append((_tokens("Synthbrook Hospital Kuala Lumpur"), ref("hosp_kl_a")))
    monkeypatch.setattr(medical_subgraph, "load_catalogue", lambda config: catalogue)
    plan = {**KNEE_PLAN, "provenance": FABRICATED, "supporting_evidence_ids": ["hosp_kl_a", "invented_9"]}
    app = real_planner([AIMessage(content="", tool_calls=[kb_call(1, "hospital", "knee Kuala Lumpur")]),
                        plan_message(plan)], build_kb(tmp_path / "kb"))
    await run(app, start_dated())
    option = (await app.aget_state(CONFIG)).values["medical_plan_options"][0]
    assert option.catalogue_match.hospital.entity_id == "hosp_kl_a"
    assert option.supporting_evidence_ids == ["hosp_kl_a"] and option.provenance is None
