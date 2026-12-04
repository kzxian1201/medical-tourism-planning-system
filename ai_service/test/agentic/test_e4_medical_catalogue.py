# ai_service/test/agentic/test_e4_medical_catalogue.py
"""E-4: medical catalogue provenance.

The system records, on each freshly parsed medical plan, which GoCare
knowledge-base hospital and treatment (2024 seed data) its names match. The
match is deterministic and strict, the model's own `provenance` is never used,
and nothing is ever marked verified. The field is system-owned like S6-B1's
recovery_days_attested: hidden from the LLM and frontend schemas, kept in dumps.

All KB data here is a throwaway fixture in tmp_path built with rag_setup.py's
own table; the real database is never opened.
"""
import json

import pytest
from pydantic import TypeAdapter

from ai_service.main import _paused_payload
from ai_service.src.agentic.graph.checkpointing import make_serializer
from ai_service.src.agentic.graph.subgraphs import medical_subgraph
from ai_service.src.agentic.models.common import DataProvenance
from ai_service.src.agentic.models.medical import (CatalogueMatch, CatalogueRef, MedicalPlanOption,
                                                   MedicalPlanningOutput)
from ai_service.src.agentic.tools.medical_catalogue import Catalogue, load_catalogue, stamp_catalogue_match
from test_graph_flow import CONFIG, agents, app, medical_option, run, start_dated  # noqa: F401
from test_kb_schema_compat import rag_setup_create_table_sql
from test_tools_common import make_config

import sqlite3
from contextlib import closing

# Retrieval mechanics; the record-level rights rule (2026-12-04) is proven in the governance tests.
pytestmark = pytest.mark.usefixtures("kb_rights_gate_neutral")


# Synthetic brand "Synthbrook" (2026-12-04: replaced the real Gleneagles names; those records are now excluded,
# see test_record_level_governance_20261204.py). Three entries of one brand keep the ambiguity case.
HOSPITALS = ["Synthbrook Hospital Kuala Lumpur", "Synthbrook Hospital Penang", "Synthbrook Hospital Medini Johor",
             "Sunway Medical Centre", "Prince Court Medical Centre"]
TREATMENTS = ["Knee Replacement Surgery", "Rhinoplasty", "In Vitro Fertilization (IVF)"]


def build_kb(tmp_path, *, broken_json_for=None):
    cfg = make_config(tmp_path)
    cfg.storage.db_dir.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(cfg.storage.db_dir / "medical_knowledge.db")) as db, db:
        db.execute(rag_setup_create_table_sql())
        rows = [(f"h{i}", "hospital", n) for i, n in enumerate(HOSPITALS)] + \
               [(f"t{i}", "treatment", n) for i, n in enumerate(TREATMENTS)] + \
               [("d0", "doctor", "Dr. Ramesh Singh")]
        for entity_id, category, name in rows:
            payload = "not-json" if name == broken_json_for else json.dumps(
                {"entity_id": entity_id, "category": category, "name": name, "data": {},
                 "provenance": {"source": "GoCare Curated Seed Data"}})
            db.execute("INSERT INTO knowledge_entities VALUES (?, ?, ?, ?, ?)",
                       (entity_id, category, name, payload, "2024-07-24T00:00:00Z"))
    return cfg


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("clinic, expected", [
    ("Synthbrook Hospital Kuala Lumpur", "Synthbrook Hospital Kuala Lumpur"),
    ("synthbrook kuala lumpur", "Synthbrook Hospital Kuala Lumpur"),
    ("Sunway Medical Centre", "Sunway Medical Centre"),
    ("Synthbrook Hospital", None),                     # three entries: ambiguous, no match
    ("Sunway Medical Centre Velocity", None),          # a different hospital
    ("KL Ortho Centre", None),
    ("Unknown", None), ("", None), (None, None),
    ("Dr. Ramesh Singh", None),                        # doctors are not hospitals
])
def test_hospital_matching_is_strict(tmp_path, clinic, expected):
    ref = load_catalogue(build_kb(tmp_path)).match("hospital", clinic)
    assert (ref.name if ref else None) == expected


@pytest.mark.parametrize("treatment, expected", [
    ("Knee replacement", "Knee Replacement Surgery"),
    ("IVF", "In Vitro Fertilization (IVF)"),
    ("Total knee replacement", None),
    ("Heart bypass", None),
])
def test_treatment_matching_is_strict(tmp_path, treatment, expected):
    ref = load_catalogue(build_kb(tmp_path)).match("treatment", treatment)
    assert (ref.name if ref else None) == expected


def test_a_match_carries_the_kb_record_date_and_source(tmp_path):
    ref = load_catalogue(build_kb(tmp_path)).match("treatment", "Knee replacement")
    assert ref == CatalogueRef(entity_id="t0", name="Knee Replacement Surgery", last_updated="2024-07-24",
                               source="GoCare Curated Seed Data")


def test_a_record_with_unreadable_json_still_matches_without_a_source(tmp_path):
    cfg = build_kb(tmp_path, broken_json_for="Rhinoplasty")
    ref = load_catalogue(cfg).match("treatment", "Rhinoplasty")
    assert ref.name == "Rhinoplasty" and ref.source is None


def test_no_or_broken_database_gives_an_empty_catalogue(tmp_path):
    cfg = make_config(tmp_path)
    assert load_catalogue(cfg).match("hospital", "Sunway Medical Centre") is None       # no file
    cfg.storage.db_dir.mkdir(parents=True)
    with closing(sqlite3.connect(cfg.storage.db_dir / "medical_knowledge.db")) as db, db:
        db.execute("CREATE TABLE other (x TEXT)")
    assert load_catalogue(cfg).match("hospital", "Sunway Medical Centre") is None       # no table


# ---------------------------------------------------------------------------
# Stamping: system-owned, overwrites, ignores the model's provenance
# ---------------------------------------------------------------------------

def test_loading_the_catalogue_leaves_no_open_database_handle(tmp_path):
    # A plain `with sqlite3.connect()` keeps the file open until garbage
    # collection; on Windows that blocks replacing or deleting the database.
    db = build_kb(tmp_path).storage.db_dir / "medical_knowledge.db"
    load_catalogue(make_config(tmp_path))
    moved = db.with_suffix(".moved")
    db.rename(moved)                       # fails on Windows while a handle is open
    moved.rename(db)


def test_the_stamp_overwrites_whatever_the_model_sent(tmp_path):
    option = MedicalPlanOption.model_validate({
        "id": "p1", "clinic_name": "Made Up Clinic", "treatment_name": "Knee replacement",
        "catalogue_match": {"hospital": {"entity_id": "fake", "name": "Verified Hospital"}},
        "provenance": {"source": "Verified official registry", "confidence_score": 1.0}})
    stamp_catalogue_match([option], load_catalogue(build_kb(tmp_path)))

    assert option.catalogue_match.hospital is None                         # the model's claim is gone
    assert option.catalogue_match.treatment.name == "Knee Replacement Surgery"


def test_an_empty_catalogue_stamps_no_matches():
    option = medical_option()
    stamp_catalogue_match([option], Catalogue())
    assert option.catalogue_match == CatalogueMatch(hospital=None, treatment=None)


def test_the_field_is_hidden_from_the_llm_and_frontend_schemas_but_kept_in_dumps():
    llm_schema = json.dumps(TypeAdapter(MedicalPlanningOutput).json_schema())
    assert "catalogue_match" not in llm_schema and "CatalogueRef" not in llm_schema
    from pathlib import Path
    contract = (Path(__file__).resolve().parents[3] / "frontend" / "types" / "generated" / "contract.schema.json")
    assert "catalogue_match" not in contract.read_text(encoding="utf-8")

    option = medical_option()
    option.catalogue_match = CatalogueMatch(treatment=CatalogueRef(entity_id="t0", name="Knee Replacement Surgery"))
    assert option.model_dump(mode="json")["catalogue_match"]["treatment"]["name"] == "Knee Replacement Surgery"


def test_the_stamp_survives_a_checkpoint_round_trip():
    option = medical_option()
    option.catalogue_match = CatalogueMatch(hospital=CatalogueRef(entity_id="h3", name="Sunway Medical Centre",
                                                                  last_updated="2024-07-24"))
    serde = make_serializer()
    assert serde.loads_typed(serde.dumps_typed(option)).catalogue_match == option.catalogue_match


def test_a_plan_stored_before_E4_loads_unclassified():
    assert MedicalPlanOption.model_validate({"clinic_name": "x"}).catalogue_match is None


# ---------------------------------------------------------------------------
# In the graph: stamped at the medical node, visible on cards and the final plan
# ---------------------------------------------------------------------------

@pytest.fixture
def kb_catalogue(tmp_path, monkeypatch):
    catalogue = load_catalogue(build_kb(tmp_path))
    monkeypatch.setattr(medical_subgraph, "load_catalogue", lambda config: catalogue)
    return catalogue


def _kb_plan():
    option = medical_option()
    option.clinic_name = "Sunway Medical Centre"
    option.provenance = DataProvenance(source="model says verified", confidence_score=1.0)
    return option


@pytest.mark.asyncio
async def test_the_medical_node_stamps_every_option(app, agents, kb_catalogue):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[_kb_plan(), medical_option(plan_id="kl-2")])
    await run(app, start_dated())
    state = (await app.aget_state(CONFIG)).values
    first, second = state["medical_plan_options"]

    assert first.catalogue_match.hospital.name == "Sunway Medical Centre"
    assert first.catalogue_match.treatment.name == "Knee Replacement Surgery"
    assert second.catalogue_match.hospital is None                         # "KL Ortho Centre" is not in the KB
    assert state["final_selected_medical_plan"].catalogue_match == first.catalogue_match


@pytest.mark.asyncio
async def test_option_cards_and_the_final_plan_carry_the_stamp(app, agents, kb_catalogue):
    agents.medical.response = MedicalPlanningOutput(medical_plan_options=[_kb_plan()])
    await run(app, start_dated())
    payload = _paused_payload("travel_dept", (await app.aget_state(CONFIG)).values)
    card = json.loads(payload.model_dump_json())["output"][0]
    assert card["catalogue_match"]["hospital"]["name"] == "Sunway Medical Centre"

    for _ in range(3):
        await run(app, None)
    proposal = json.loads((await app.aget_state(CONFIG)).values["final_proposal"].model_dump_json())
    selected = proposal["medical_plan"]["selected_plan"]
    assert selected["catalogue_match"]["treatment"]["last_updated"] == "2024-07-24"
    assert selected["catalogue_match"]["hospital"]["source"] == "GoCare Curated Seed Data"
