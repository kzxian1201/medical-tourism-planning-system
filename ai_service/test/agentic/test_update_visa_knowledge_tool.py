# ai_service/test/agentic/test_update_visa_knowledge_tool.py
import pytest

from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.tools.update_visa_knowledge_tool import create_update_visa_knowledge_tool
from test_tools_common import make_config


@pytest.mark.asyncio
async def test_visa_update_creates_review_event(tmp_path):
    result = await create_update_visa_knowledge_tool(make_config(tmp_path)).ainvoke({
        "nationality": " Malaysia ",
        "destination": " Thailand ",
        "latest_rules": " Medical visa rule update ",
        "source_id": "official-source",
    })
    assert result.status == OperationStatus.SUCCESS
    assert result.event.entity_id == "malaysia_thailand_medical"
    assert result.event.operation == "update"
    assert result.event.payload["latest_rules"] == "Medical visa rule update"
    assert result.event.source_id == "official-source"


@pytest.mark.asyncio
async def test_visa_update_uses_default_source(tmp_path):
    result = await create_update_visa_knowledge_tool(make_config(tmp_path)).ainvoke({
        "nationality": "Malaysia",
        "destination": "Japan",
        "latest_rules": "Rules",
    })
    assert result.event.source_id == "web_research"
