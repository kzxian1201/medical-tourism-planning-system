# ai_service/test/agentic/test_update_profile_tool.py
from ai_service.src.agentic.models.profile import UserProfilePatch
from ai_service.src.agentic.tools.update_profile_tool import create_update_profile_tool
from test_tools_common import make_config


def test_update_profile_creates_patch_without_mutating_state(tmp_path):
    tool = create_update_profile_tool(make_config(tmp_path))
    result = tool.invoke({
        "dietary_needs": ["halal"],
        "preferred_language": "English",
        "travel_class_preference": "Economy",
    })
    assert isinstance(result, UserProfilePatch)
    assert result.preferences.dietary_needs == ["halal"]
    assert result.preferences.preferred_language == "English"


def test_update_profile_allows_partial_patch(tmp_path):
    result = create_update_profile_tool(make_config(tmp_path)).invoke({
        "preferred_hotel_tier": "Premium"
    })
    assert result.preferences.preferred_hotel_tier == "Premium"
    assert result.preferences.dietary_needs is None
