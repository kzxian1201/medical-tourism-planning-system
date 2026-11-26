# ai_service/src/agentic/graph/subgraphs/tool_outputs.py
"""Read structured tool results back out of an agent run.

Tools never touch graph state directly. They return typed objects (profile
patches, knowledge-update events) which end up serialised in ToolMessages.
The subgraph that ran the agent collects them here and hands them to the
state reducers, so every state change goes through one place.
"""
from __future__ import annotations

import logging
from typing import Iterable, List, Optional, Sequence

from langchain_core.messages import BaseMessage, ToolMessage
from pydantic import ValidationError

from ...models.common import KnowledgeUpdateEvent
from ...models.profile import PreferencePatch, TripPatch, UserProfilePatch
from ...tools.update_visa_knowledge_tool import VisaKnowledgeUpdateOutput

PROFILE_TOOL = "update_user_preferences"
VISA_TOOL = "update_visa_knowledge_tool"

logger = logging.getLogger(__name__)


def _tool_messages(messages: Iterable[BaseMessage], name: str) -> List[ToolMessage]:
    return [
        m for m in messages
        if isinstance(m, ToolMessage) and m.name == name and m.status != "error"
    ]


def _content_text(message: ToolMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    # Content blocks: join the text parts.
    return "".join(
        block.get("text", "") if isinstance(block, dict) else str(block)
        for block in content
    )


def collect_profile_patch(messages: Sequence[BaseMessage]) -> Optional[UserProfilePatch]:
    """Merge every preference/trip patch from the run into one patch.

    Later calls win field by field, which matches what the user said last.
    Returns None when the agent did not call the profile tool.
    """
    preferences: dict = {}
    trip: dict = {}
    found = False

    for message in _tool_messages(messages, PROFILE_TOOL):
        try:
            patch = UserProfilePatch.model_validate_json(_content_text(message))
        except ValidationError:
            logger.warning("Ignoring unparseable profile patch from %s", message.tool_call_id)
            continue
        found = True
        if patch.preferences is not None:
            preferences.update(patch.preferences.model_dump(exclude_none=True))
        if patch.current_trip is not None:
            trip.update(patch.current_trip.model_dump(exclude_none=True))

    if not found:
        return None
    return UserProfilePatch(
        preferences=PreferencePatch(**preferences) if preferences else None,
        current_trip=TripPatch(**trip) if trip else None,
    )


def collect_knowledge_events(messages: Sequence[BaseMessage]) -> List[KnowledgeUpdateEvent]:
    """Pull visa knowledge-update events (for human review) out of a run."""
    events: List[KnowledgeUpdateEvent] = []
    for message in _tool_messages(messages, VISA_TOOL):
        try:
            output = VisaKnowledgeUpdateOutput.model_validate_json(_content_text(message))
            events.append(output.event)
        except ValidationError:
            logger.warning("Ignoring unparseable visa update from %s", message.tool_call_id)
    return events
