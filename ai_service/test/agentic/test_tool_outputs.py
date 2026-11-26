# ai_service/test/agentic/test_tool_outputs.py
import pytest
from langchain_core.messages import AIMessage, ToolMessage

from ai_service.src.agentic.graph.subgraphs.tool_outputs import (
    collect_knowledge_events,
    collect_profile_patch,
)
from ai_service.src.agentic.models.profile import UserProfilePatch
from ai_service.src.agentic.tools.update_profile_tool import create_update_profile_tool
from ai_service.src.agentic.tools.update_visa_knowledge_tool import create_update_visa_knowledge_tool
from test_tools_common import make_config


def _as_tool_message(tool, args, call_id):
    # Mirrors what ToolNode does: invoke with a tool call so we get a ToolMessage back.
    return tool.invoke({"type": "tool_call", "name": tool.name, "args": args, "id": call_id})


def test_profile_tool_output_round_trips_through_tool_message(tmp_path):
    tool = create_update_profile_tool(make_config(tmp_path))
    msg = _as_tool_message(tool, {"dietary_needs": ["halal"]}, "c1")
    assert isinstance(msg, ToolMessage)

    patch = collect_profile_patch([msg])
    assert isinstance(patch, UserProfilePatch)
    assert patch.preferences.dietary_needs == ["halal"]


def test_later_profile_calls_win_per_field(tmp_path):
    tool = create_update_profile_tool(make_config(tmp_path))
    first = _as_tool_message(tool, {"dietary_needs": ["halal"], "preferred_language": "Malay"}, "c1")
    second = _as_tool_message(tool, {"dietary_needs": ["vegetarian"]}, "c2")

    patch = collect_profile_patch([AIMessage(content="x"), first, second])
    assert patch.preferences.dietary_needs == ["vegetarian"]
    assert patch.preferences.preferred_language == "Malay"


def test_no_profile_tool_call_means_no_patch():
    assert collect_profile_patch([AIMessage(content="nothing to update")]) is None


def test_failed_tool_calls_are_ignored():
    bad = ToolMessage(content="boom", tool_call_id="c9", name="update_user_preferences", status="error")
    assert collect_profile_patch([bad]) is None


@pytest.mark.asyncio
async def test_visa_events_are_collected_for_review(tmp_path):
    tool = create_update_visa_knowledge_tool(make_config(tmp_path))
    msg = await tool.ainvoke({
        "type": "tool_call",
        "name": tool.name,
        "args": {"nationality": "Indonesia", "destination": "Malaysia", "latest_rules": "Visa-free 30 days"},
        "id": "v1",
    })
    events = collect_knowledge_events([msg])
    assert len(events) == 1
    assert events[0].entity_id == "indonesia_malaysia_medical"
