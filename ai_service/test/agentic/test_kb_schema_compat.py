# ai_service/test/agentic/test_kb_schema_compat.py
"""Stage 0 DB-1: the knowledge-base tool works with the schema rag_setup.py creates.

rag_setup.py builds knowledge_entities without a conflict_warning column (the
value is kept in full_json), but the tool used to SELECT that column, so every
lookup on the real database failed with "no such column". The fixture here uses
rag_setup.py's own CREATE TABLE statement, read from its source (not imported:
importing it would load the project .env and the curator agents).

Compatibility kept: when a database does have the column, it is still read, as
the fallback after the JSON value. The real database is never opened.
"""
import ast
import json
from pathlib import Path

import aiosqlite
import pytest

from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool
from test_tools_common import make_config

# Retrieval mechanics; the record-level rights rule (2026-12-04) is proven in the governance tests.
pytestmark = pytest.mark.usefixtures("kb_rights_gate_neutral")


RAG_SETUP = Path(__file__).resolve().parents[2] / "rag_setup.py"


def rag_setup_create_table_sql() -> str:
    """The CREATE_TABLE_SQL string literal from rag_setup.py, exactly as written."""
    for node in ast.parse(RAG_SETUP.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "CREATE_TABLE_SQL" for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError("CREATE_TABLE_SQL not found in rag_setup.py")


def entity(entity_id, category, name, data, **extra):
    return {"entity_id": entity_id, "category": category, "name": name, "data": data,
            "provenance": {"source": "GoCare Curated Seed Data", "source_url": "internal://seed_file"}, **extra}


# Shaped like the real catalogue rows: every catalogue entity carries a
# conflict_warning key in its JSON (empty in the current seed data);
# metadata and airport rows have none.
ROWS = [
    entity("t-knee", "treatment", "Knee Replacement Surgery",
           {"cost_estimate_usd": "$10,000 - $16,000", "estimated_recovery_time": "6-12 weeks"}, conflict_warning=None),
    entity("h-sunway", "hospital", "Sunway Medical Centre",
           {"location": "Kuala Lumpur", "key_specializations": ["orthopaedics"]}, conflict_warning=""),
    entity("d-singh", "doctor", "Dr. Ramesh Singh",
           {"specialty": "orthopaedic surgery", "affiliated_hospital": "Sunway Medical Centre"},
           conflict_warning="Two sources disagree on years of experience."),
    # Data governance (2026-12-02): doctor records are withheld at runtime, so the JSON conflict note is also
    # carried by a hospital row that the tool still returns.
    entity("h-penang", "hospital", "Penang Example Hospital", {"location": "Penang"},
           conflict_warning="Two sources disagree on years of experience."),
    entity("meta-1", "metadata", "schema_version", {"version": 2}),
    entity("KUL", "airport", "Kuala Lumpur International Airport", {"iata": "KUL"}),
]


async def rag_setup_db(path, rows=ROWS):
    """A database with exactly rag_setup.py's table (no conflict_warning column)."""
    async with aiosqlite.connect(path) as db:
        await db.execute(rag_setup_create_table_sql())
        await db.executemany(
            "INSERT OR REPLACE INTO knowledge_entities (entity_id, category, name, full_json, last_updated) "
            "VALUES (?, ?, ?, ?, ?)",
            [(r["entity_id"], r["category"], r["name"], json.dumps(r), "2024-07-24T00:00:00Z") for r in rows])
        await db.commit()


async def legacy_db(path, payload, column_value):
    """An older/extended schema that does have the conflict_warning column."""
    async with aiosqlite.connect(path) as db:
        await db.execute("CREATE TABLE knowledge_entities (entity_id TEXT, category TEXT, name TEXT, "
                         "full_json TEXT, last_updated TEXT, conflict_warning TEXT)")
        await db.execute("INSERT INTO knowledge_entities VALUES (?, ?, ?, ?, ?, ?)",
                         ("h-1", "hospital", "KL Hospital", json.dumps(payload), None, column_value))
        await db.commit()


@pytest.fixture
def config(tmp_path):
    cfg = make_config(tmp_path)
    cfg.storage.db_dir.mkdir(parents=True)
    return cfg


async def lookup(config, category, query):
    return await create_medical_knowledge_base_tool(config).ainvoke({"category": category, "query": query})


def test_the_fixture_uses_rag_setups_exact_schema():
    sql = rag_setup_create_table_sql()
    assert "knowledge_entities" in sql and "conflict_warning" not in sql


@pytest.mark.asyncio
@pytest.mark.parametrize("category, query, expected", [
    ("treatment", "knee replacement", "t-knee"),
    ("hospital", "Kuala Lumpur", "h-sunway"),
])
async def test_catalogue_lookups_work_on_the_rag_setup_schema(config, category, query, expected):
    await rag_setup_db(config.storage.db_dir / "medical_knowledge.db")
    result = await lookup(config, category, query)
    assert result.status == OperationStatus.SUCCESS, result.error
    assert [e.entity_id for e in result.matched_entities] == [expected]


@pytest.mark.asyncio
async def test_doctor_rows_on_the_rag_setup_schema_are_withheld(config):
    # Was a SUCCESS lookup of d-singh; since 2026-12-02 the doctor category is withheld (policies/data_governance.py).
    await rag_setup_db(config.storage.db_dir / "medical_knowledge.db")
    result = await lookup(config, "doctor", "orthopaedic")
    assert result.status == OperationStatus.PARTIAL, result.error
    assert result.results == [] and result.matched_entities == []


@pytest.mark.asyncio
async def test_a_json_conflict_note_is_reported_on_the_rag_setup_schema(config):
    await rag_setup_db(config.storage.db_dir / "medical_knowledge.db")
    result = await lookup(config, "hospital", "Penang Example")
    assert result.results[0]["_entity_id"] == "h-penang"
    assert result.results[0]["_ATTENTION_CONFLICT"] == "Two sources disagree on years of experience."


@pytest.mark.asyncio
async def test_empty_json_conflict_values_raise_no_attention(config):
    await rag_setup_db(config.storage.db_dir / "medical_knowledge.db")
    for category, query in (("treatment", "knee"), ("hospital", "Sunway")):
        result = await lookup(config, category, query)
        assert result.status == OperationStatus.SUCCESS
        assert "_ATTENTION_CONFLICT" not in result.results[0]


@pytest.mark.asyncio
@pytest.mark.parametrize("category, query", [("metadata", "schema_version"), ("airport", "KUL")])
async def test_rows_without_a_json_conflict_key_do_not_fail(config, category, query):
    await rag_setup_db(config.storage.db_dir / "medical_knowledge.db")
    result = await lookup(config, category, query)
    assert result.status == OperationStatus.SUCCESS, result.error
    assert result.matched_entities[0].conflict_warning is None


@pytest.mark.asyncio
async def test_with_the_column_the_json_value_still_wins(config):
    await legacy_db(config.storage.db_dir / "medical_knowledge.db",
                    entity("h-1", "hospital", "KL Hospital", {"city": "Kuala Lumpur"}, conflict_warning="from JSON"),
                    column_value="from column")
    result = await lookup(config, "hospital", "Kuala Lumpur")
    assert result.results[0]["_ATTENTION_CONFLICT"] == "from JSON"


@pytest.mark.asyncio
@pytest.mark.parametrize("payload_extra", [{}, {"conflict_warning": None}, {"conflict_warning": ""}])
async def test_with_the_column_it_is_the_fallback_when_json_has_none(config, payload_extra):
    await legacy_db(config.storage.db_dir / "medical_knowledge.db",
                    entity("h-1", "hospital", "KL Hospital", {"city": "Kuala Lumpur"}, **payload_extra),
                    column_value="from column")
    result = await lookup(config, "hospital", "Kuala Lumpur")
    assert result.results[0]["_ATTENTION_CONFLICT"] == "from column"


@pytest.mark.asyncio
async def test_a_missing_table_still_fails_cleanly(config):
    async with aiosqlite.connect(config.storage.db_dir / "medical_knowledge.db") as db:
        await db.execute("CREATE TABLE something_else (x TEXT)")
        await db.commit()
    result = await lookup(config, "hospital", "anything")
    assert result.status == OperationStatus.FAILED and "knowledge_entities" in (result.error or "")
