# ai_service/test/agentic/test_insurance_quote_tool.py
import pytest

from ai_service.src.agentic.models.common import OperationStatus
from ai_service.src.agentic.tools.insurance_quote_tool import create_insurance_quote_tool
from test_tools_common import make_config
from pydantic import ValidationError

@pytest.mark.asyncio
async def test_insurance_standard_estimate(tmp_path):
    result = await create_insurance_quote_tool(make_config(tmp_path)).ainvoke({
        "duration_days": 10, "destination": "Malaysia"
    })
    assert result.status == OperationStatus.SUCCESS
    assert result.estimate.amount == 25.0
    assert result.estimate.currency == "USD"
    assert result.provider_status == "ESTIMATE_ONLY"
    assert result.provenance.is_mock_data is False


@pytest.mark.asyncio
async def test_insurance_risk_multiplier(tmp_path):
    result = await create_insurance_quote_tool(make_config(tmp_path)).ainvoke({
        "duration_days": 10, "destination": "United States"
    })
    assert result.estimate.amount == 30.0


@pytest.mark.asyncio
async def test_insurance_invalid_duration(tmp_path):
    tool = create_insurance_quote_tool(make_config(tmp_path))

    with pytest.raises(ValidationError) as exc_info:
        await tool.ainvoke({
            "duration_days": 0,
            "destination": "Malaysia",
        })

    assert "duration_days" in str(exc_info.value)
