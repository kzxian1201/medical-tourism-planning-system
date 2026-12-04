# ai_service/test/agentic/test_h2_kb_alias_and_order.py
"""H-2 (owner-approved 2026-11-25): query-side alias and deterministic tie-break in the KB tool.

Synthetic database in tmp_path only; the Active KB is never opened here (the
fixed 30-case regression on a copy of it is run by run_kb_lookup_eval.py).
"""
import json

import aiosqlite
import pytest
import pytest_asyncio

from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.tools import medical_knowledge_base_tool as mod
from ai_service.src.agentic.tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool
from test_tools_common import make_config

# Retrieval mechanics; the record-level rights rule (2026-12-04) is proven in the governance tests.
pytestmark = pytest.mark.usefixtures("kb_rights_gate_neutral")


RECORDS = [
    # (entity_id, category, name, data)
    ("t_knee", "treatment", "Knee Replacement Surgery", {"specialty": "orthopaedics"}),
    ("t_cat", "treatment", "Cataract Surgery", {"specialty": "ophthalmology"}),
    ("h_sun", "hospital", "Sunway Medical Centre", {"city": "Selangor"}),
    ("h_pc", "hospital", "Prince Court Medical Centre", {"city": "Kuala Lumpur"}),
    ("h_mah", "hospital", "Mahkota Medical Centre", {"city": "Melaka"}),
    # Matches "medical centre" only through its data: name relevance 0.
    ("h_gle", "hospital", "Synthbrook Hospital", {"note": "a medical centre in Kuala Lumpur"}),  # synthetic (was a real brand)
    # Two records with the same name: the entity id decides, stably.
    ("h_twin_b", "hospital", "Twin Clinic", {"city": "Ipoh"}),
    ("h_twin_a", "hospital", "Twin Clinic", {"city": "Ipoh"}),
]


async def make_db(path):
    async with aiosqlite.connect(path) as db:
        await db.execute("CREATE TABLE knowledge_entities (entity_id TEXT, category TEXT, name TEXT, "
                         "full_json TEXT, last_updated TEXT)")
        for eid, cat, name, data in RECORDS:
            payload = {"entity_id": eid, "category": cat, "name": name, "data": data,
                       "provenance": {"source": "synthetic test record", "is_mock_data": True}}
            await db.execute("INSERT INTO knowledge_entities VALUES (?,?,?,?,?)",
                             (eid, cat, name, json.dumps(payload), None))
        await db.commit()


@pytest_asyncio.fixture
async def kb(tmp_path):
    config = make_config(tmp_path)
    config.storage.db_dir.mkdir(parents=True)
    await make_db(config.storage.db_dir / "medical_knowledge.db")
    tool = create_medical_knowledge_base_tool(config)

    async def ask(category, query):
        return await tool.ainvoke({"category": category, "query": query})
    return ask


def ids(out):
    return [e.entity_id for e in out.matched_entities]


@pytest_asyncio.fixture
async def kb_keyword(tmp_path):
    """The same KB with the keyword strategy pinned: the H-2 ordering rule (B1) is a keyword-match rule; the runtime
    default became bm25 on 2026-12-02, keyword remains the explicit override / rollback."""
    config = make_config(tmp_path)
    config.kb_retrieval = "keyword"
    config.storage.db_dir.mkdir(parents=True)
    await make_db(config.storage.db_dir / "medical_knowledge.db")
    tool = create_medical_knowledge_base_tool(config)

    async def ask(category, query):
        return await tool.ainvoke({"category": category, "query": query})
    return ask


# --- A. alias -----------------------------------------------------------------

def test_A1_the_alias_maps_arthroplasty_and_drops_total_only_then():
    assert mod._normalize_terms("Total Knee Arthroplasty") == ["knee", "replacement"]
    assert mod._normalize_terms("Total Knee Replacement") == ["total", "knee", "replacement"]   # no alias, unchanged
    assert mod._normalize_terms("total") == ["total"]                                           # never widened
    assert mod._normalize_terms("  Kuala   Lumpur cardiology ") == ["kuala", "lumpur", "cardiology"]


def test_A2_the_alias_table_is_small_and_explicit():
    assert mod.QUERY_ALIASES == {"arthroplasty": "replacement"}
    assert mod.ALIAS_MODIFIERS == frozenset({"total"})


@pytest.mark.asyncio
async def test_A3_total_knee_arthroplasty_finds_knee_replacement(kb):
    out = await kb("treatment", "Total Knee Arthroplasty")
    assert out.status is OperationStatus.SUCCESS and ids(out) == ["t_knee"]
    assert out.query_terms == ["knee", "replacement"]                  # the rewrite is visible


@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["Total Hip Arthroplasty", "Hip Arthroplasty", "Hip Replacement"])
async def test_A4_hip_never_reaches_the_knee_record(kb, query):
    out = await kb("treatment", query)
    assert out.status is OperationStatus.PARTIAL and out.results == []


@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["Total", "Dental Implants", "Total Dental Arthroplasty"])
async def test_A5_absent_treatments_stay_empty(kb, query):
    assert (await kb("treatment", query)).results == []


# --- B. deterministic order ---------------------------------------------------------

@pytest.mark.asyncio
async def test_B1_name_relevance_first_then_name_ascending(kb_keyword):
    out = await kb_keyword("hospital", "Medical Centre")
    # The three with both terms in their name, A-Z; the data-only match comes after them.
    assert ids(out) == ["h_mah", "h_pc", "h_sun"]


@pytest.mark.asyncio
async def test_B2_identical_names_are_ordered_by_entity_id(kb):
    assert ids(await kb("hospital", "Twin Clinic")) == ["h_twin_a", "h_twin_b"]


@pytest.mark.asyncio
async def test_B3_repeated_queries_give_the_same_order(kb):
    runs = [ids(await kb("hospital", "Medical Centre")) for _ in range(5)]
    assert all(r == runs[0] for r in runs)


# --- C. top-3 and truncation disclosure ----------------------------------------------------

@pytest.mark.asyncio
async def test_C1_top3_unchanged_and_truncation_disclosed(kb):
    out = await kb("hospital", "Medical Centre")
    assert mod.TOP_K == 3 and out.top_k == 3 and len(out.results) == 3
    assert (out.total_matches, out.truncated) == (4, True)
    assert "1 more matched but are not shown (top 3 only)" in out.message


@pytest.mark.asyncio
async def test_C2_no_truncation_note_when_everything_fits(kb):
    out = await kb("hospital", "Twin Clinic")
    assert (out.total_matches, out.truncated) == (2, False) and "not shown" not in out.message
