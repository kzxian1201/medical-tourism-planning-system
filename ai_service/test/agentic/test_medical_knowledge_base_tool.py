# ai_service/test/agentic/test_medical_knowledge_base_tool.py
import json

import aiosqlite
import pytest

from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.tools import medical_knowledge_base_tool as mod
from ai_service.src.agentic.tools.medical_knowledge_base_tool import create_medical_knowledge_base_tool
from test_tools_common import make_config

# Retrieval mechanics; the record-level rights rule (2026-12-04) is proven in the governance tests.
pytestmark = pytest.mark.usefixtures("kb_rights_gate_neutral")



async def create_db(path):
    async with aiosqlite.connect(path) as db:
        await db.execute("""
            CREATE TABLE knowledge_entities (
                entity_id INTEGER,
                category TEXT,
                name TEXT,
                full_json TEXT,
                last_updated TEXT,
                conflict_warning TEXT
            )
        """)
        rows = [
            (1, "hospital", "KL Medical Centre", json.dumps({
                "entity_id": "h1", "category": "hospital", "name": "KL Medical Centre",
                "data": {"city": "Kuala Lumpur", "specialty": "cardiology"},
                "provenance": {"source": "seed", "confidence_score": 0.9, "authority_score": 0.8},
            }), None, None),
            (2, "hospital", "Other Hospital", json.dumps({
                "entity_id": "h2", "category": "hospital", "name": "Other Hospital",
                "data": {"city": "Penang", "specialty": "orthopedic"},
                "provenance": {"source": "seed"},
            }), None, "conflict"),
            (3, "hospital", "Broken", "not-json", None, None),
        ]
        await db.executemany("INSERT INTO knowledge_entities VALUES (?, ?, ?, ?, ?, ?)", rows)
        await db.commit()


@pytest.mark.asyncio
async def test_medical_kb_returns_exact_matches(tmp_path):
    config = make_config(tmp_path)
    config.storage.db_dir.mkdir(parents=True)
    await create_db(config.storage.db_dir / "medical_knowledge.db")
    result = await create_medical_knowledge_base_tool(config).ainvoke({
        "category": "hospital", "query": "cardiology Kuala Lumpur"
    })
    assert result.status == OperationStatus.SUCCESS
    assert len(result.results) == 1
    assert result.matched_entities[0].entity_id == "h1"


@pytest.mark.asyncio
async def test_medical_kb_returns_partial_for_no_match(tmp_path):
    config = make_config(tmp_path)
    config.storage.db_dir.mkdir(parents=True)
    await create_db(config.storage.db_dir / "medical_knowledge.db")
    result = await create_medical_knowledge_base_tool(config).ainvoke({
        "category": "hospital", "query": "dentistry Mars"
    })
    assert result.status == OperationStatus.PARTIAL
    assert result.results == []


@pytest.mark.asyncio
async def test_medical_kb_fails_when_db_missing(tmp_path):
    result = await create_medical_knowledge_base_tool(make_config(tmp_path)).ainvoke({
        "category": "hospital", "query": "cardiology"
    })
    assert result.status == OperationStatus.FAILED


def test_medical_kb_term_normalization():
    assert mod._normalize_terms("  Kuala   Lumpur cardiology ") == ["kuala", "lumpur", "cardiology"]
