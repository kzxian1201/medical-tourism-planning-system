# ai_service/test/agentic/test_db_write_tool.py
import json

import pytest

from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.tools import db_write_tool as mod
from ai_service.src.agentic.tools.db_write_tool import create_db_write_tool
from test_tools_common import make_config


def test_checksum_is_stable():
    data = {"b": 2, "a": "test"}
    assert mod._calculate_checksum(data) == mod._calculate_checksum({"a": "test", "b": 2})


@pytest.mark.asyncio
async def test_db_write_creates_review_queue(tmp_path):
    config = make_config(tmp_path)
    result = await create_db_write_tool(config).ainvoke({
        "category": "hospital",
        "data": {"name": "Example Hospital"},
    })
    assert result.status == OperationStatus.SUCCESS
    stored = json.loads(config.storage.pending_review_file.read_text(encoding="utf-8"))
    item = stored["hospital"][0]
    assert item["name"] == "Example Hospital"
    assert item["meta_status"] == "PENDING_HUMAN_REVIEW"
    assert item["meta_source_agent"] == "GoCare_Agent_v1"
    assert item["meta_checksum"] == result.data["checksum"]


@pytest.mark.asyncio
async def test_db_write_appends_existing_queue(tmp_path):
    config = make_config(tmp_path)
    config.storage.pending_review_file.parent.mkdir(parents=True, exist_ok=True)
    config.storage.pending_review_file.write_text(json.dumps({"hospital": [{"name": "old"}]}), encoding="utf-8")
    result = await create_db_write_tool(config).ainvoke({
        "category": "hospital", "data": {"name": "new"}
    })
    stored = json.loads(config.storage.pending_review_file.read_text(encoding="utf-8"))
    assert result.status == OperationStatus.SUCCESS
    assert len(stored["hospital"]) == 2


@pytest.mark.asyncio
async def test_db_write_recovers_from_malformed_existing_json(tmp_path):
    config = make_config(tmp_path)
    config.storage.pending_review_file.parent.mkdir(parents=True, exist_ok=True)
    config.storage.pending_review_file.write_text("not json", encoding="utf-8")
    result = await create_db_write_tool(config).ainvoke({
        "category": "hospital", "data": {"name": "new"}
    })
    assert result.status == OperationStatus.SUCCESS


@pytest.mark.asyncio
async def test_db_write_returns_failed_on_unwritable_target(tmp_path):
    config = make_config(tmp_path)
    config.storage.pending_review_file = tmp_path / "missing" / "queue.json"
    # Parent creation is supported, so force the write path through a directory.
    config.storage.pending_review_file = tmp_path / "queue_dir"
    config.storage.pending_review_file.mkdir()
    result = await create_db_write_tool(config).ainvoke({"category": "x", "data": {"a": 1}})
    assert result.status == OperationStatus.FAILED
