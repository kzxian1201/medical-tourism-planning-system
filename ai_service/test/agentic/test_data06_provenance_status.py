# ai_service/test/agentic/test_data06_provenance_status.py
"""DATA-06: a record's verification status survives from the knowledge base to the final plan.

The status is read by code from the stored record and is never upgraded: a
record that states none is "unknown", mock data is "synthetic", and nothing the
planner writes changes it. Scripted (fake) agents only; every database is built
in tmp_path.
"""
import json
import sqlite3
from contextlib import closing

import pytest

from ai_service import kb_rebuild as kb
from ai_service.src.agentic.graph.checkpointing import make_serializer
from ai_service.src.agentic.graph.subgraphs import medical_subgraph
from ai_service.src.agentic.models.common import DataProvenance
from ai_service.src.agentic.models.medical import CatalogueRef, MedicalPlanningOutput
from ai_service.src.agentic.tools import medical_knowledge_base_tool as kb_tool
from ai_service.src.agentic.tools.medical_catalogue import load_catalogue
from ai_service.src.agentic.tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool
from test_graph_flow import CONFIG, agents, app, medical_option, run, start_dated  # noqa: F401
from test_tools_common import make_config

# Retrieval mechanics; the record-level rights rule (2026-12-04) is proven in the governance tests.
pytestmark = pytest.mark.usefixtures("kb_rights_gate_neutral")



def _rebuilt_config(tmp_path):
    source = tmp_path / "old.db"
    with closing(sqlite3.connect(source)) as db:
        db.execute(kb.CREATE_TABLE_SQL)
        db.commit()
    config = make_config(tmp_path)
    kb.rebuild(source, config.storage.db_dir / "medical_knowledge.db")
    return config


def _config_with(tmp_path, *payloads):
    config = make_config(tmp_path)
    config.storage.db_dir.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(config.storage.db_dir / "medical_knowledge.db")) as db:
        db.execute(kb.CREATE_TABLE_SQL)
        for p in payloads:
            db.execute("INSERT INTO knowledge_entities VALUES (?, ?, ?, ?, ?)",
                       (p["entity_id"], p["category"], p["name"], json.dumps(p), None))
        db.commit()
    return config


async def _lookup(config, category, query):
    return await create_medical_knowledge_base_tool(config).ainvoke({"category": category, "query": query})


# ---------------------------------------------------------------------------
# The lookup tool reports the stored status as structured data
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_rebuilt_records_carry_their_status_and_no_invented_scores(tmp_path):
    config = _rebuilt_config(tmp_path)
    hospital = (await _lookup(config, "hospital", "sunway")).results[0]
    assert hospital["_verification_status"] == "recorded_unverified"
    assert "not verified" in hospital["_verification_note"]
    assert hospital["provenance"]["confidence_score"] is None
    assert hospital["provenance"]["authority_score"] is None

    # Data governance (2026-12-02, R-3): doctor records are withheld at runtime, so the doctor entry that used to
    # carry this check is never returned. The same mechanism is checked on a record that is still returned.
    doctor = await _lookup(config, "doctor", "ramesh")
    assert doctor.results == [] and doctor.withheld_category is not None
    treatment = (await _lookup(config, "treatment", "knee replacement")).results[0]
    assert treatment["_verification_status"] == "unknown"
    assert {"estimated_market_cost_range_usd_min", "typical_hospital_stay"} <= set(treatment["_unsupported_fields"])
    assert treatment["_date_status"] == kb_tool.DATE_UNKNOWN


@pytest.mark.parametrize("provenance, expected", [
    ({"source": "seed"}, "unknown"),                                       # states nothing
    ({"source": "seed", "verification_status": "trusted"}, "unknown"),     # not in the vocabulary
    ({"source": "seed", "verification_status": "VERIFIED"}, "unknown"),    # never normalised upward
    ({"source": "seed", "is_mock_data": True}, "synthetic"),
    ({"source": "seed", "verification_status": "recorded_unverified"}, "recorded_unverified"),
    ({"source": "seed", "verification_status": "synthetic"}, "synthetic"),
    ("not a dict", "unknown"),
])
def test_status_is_read_as_stored_and_never_upgraded(provenance, expected):
    assert kb_tool.verification_status(provenance) == expected


@pytest.mark.asyncio
async def test_an_old_format_record_without_status_is_unknown_not_verified(tmp_path):
    config = _config_with(tmp_path, {"entity_id": "h1", "category": "hospital", "name": "Sunway Medical Centre",
                                     "data": {}, "provenance": {"source": "GoCare Curated Seed Data",
                                                                "confidence_score": 1.0}})
    result = (await _lookup(config, "hospital", "sunway")).results[0]
    assert result["_verification_status"] == "unknown"
    assert result["_unsupported_fields"] == []
    assert result["provenance"]["confidence_score"] == 1.0                 # a stored score is kept as stored


@pytest.mark.asyncio
async def test_synthetic_data_is_never_reported_as_a_verified_provider(tmp_path):
    config = _config_with(tmp_path, {"entity_id": "h1", "category": "hospital", "name": "Demo Hospital",
                                     "data": {}, "provenance": {"source": "demo", "is_mock_data": True}})
    result = (await _lookup(config, "hospital", "demo")).results[0]
    assert result["_verification_status"] == "synthetic"
    assert "Synthetic" in result["_verification_note"]
    ref = load_catalogue(config).match("hospital", "Demo Hospital")
    assert ref.verification_status == "synthetic"


# ---------------------------------------------------------------------------
# Through the graph: the planner cannot change the stamped status
# ---------------------------------------------------------------------------

@pytest.fixture
def rebuilt_catalogue(tmp_path, monkeypatch):
    catalogue = load_catalogue(_rebuilt_config(tmp_path))
    monkeypatch.setattr(medical_subgraph, "load_catalogue", lambda config: catalogue)
    return catalogue


def _planner_claims_verified():
    option = medical_option()
    option.clinic_name = "Sunway Medical Centre"
    option.treatment_name = "Knee Replacement Surgery"
    option.provenance = DataProvenance(source="verified by the planner", confidence_score=1.0, authority_score=1.0)
    return option


@pytest.mark.asyncio
async def test_the_stamped_status_comes_from_the_record_not_the_planner(app, agents, rebuilt_catalogue):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[_planner_claims_verified()])
    await run(app, start_dated())
    option = (await app.aget_state(CONFIG)).values["medical_plan_options"][0]
    assert option.catalogue_match.hospital.verification_status == "recorded_unverified"
    assert option.catalogue_match.treatment.verification_status == "unknown"
    assert option.catalogue_match.hospital.last_updated is None and option.catalogue_match.treatment.last_updated is None


@pytest.mark.asyncio
async def test_the_status_survives_to_the_final_plan(app, agents, rebuilt_catalogue):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[_planner_claims_verified()])
    await run(app, start_dated())
    for _ in range(3):
        await run(app, None)
    proposal = json.loads((await app.aget_state(CONFIG)).values["final_proposal"].model_dump_json())
    match = proposal["medical_plan"]["selected_plan"]["catalogue_match"]
    assert match["hospital"]["verification_status"] == "recorded_unverified"
    assert match["treatment"]["verification_status"] == "unknown"
    assert "verified" not in {match["hospital"]["verification_status"], match["treatment"]["verification_status"]}


@pytest.mark.asyncio
async def test_a_plan_outside_the_catalogue_has_no_status_to_borrow(app, agents, rebuilt_catalogue):
    option = medical_option(plan_id="kl-2")                     # "KL Ortho Centre" is not in the KB
    option.provenance = DataProvenance(source="verified", confidence_score=1.0)
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[option])
    await run(app, start_dated())
    stored = (await app.aget_state(CONFIG)).values["medical_plan_options"][0]
    assert stored.catalogue_match.hospital is None


def test_a_catalogue_ref_saved_before_data06_loads_as_unknown():
    old = {"entity_id": "h3", "name": "Sunway Medical Centre", "last_updated": "2024-07-24"}
    ref = CatalogueRef.model_validate(old)
    assert ref.verification_status == "unknown"
    serde = make_serializer()
    assert serde.loads_typed(serde.dumps_typed(ref)).verification_status == "unknown"
