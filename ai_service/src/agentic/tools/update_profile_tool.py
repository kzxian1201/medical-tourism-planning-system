# ai_service/src/agentic/tools/update_profile_tool.py
from __future__ import annotations
from typing import List, Optional
from langchain_core.tools import tool
from ..config import AppConfig
from ..logger import logging
from ..models.profile import PreferencePatch, UserProfilePatch

def create_update_profile_tool(config: AppConfig):
    """
    Produce an explicit profile patch.

    The tool does not mutate memory itself. The graph/state reducer owns
    persistence and merge semantics.
    """

    @tool(
        "update_user_preferences",
        args_schema=PreferencePatch,
    )
    def update_user_preferences(
        dietary_needs: Optional[List[str]] = None,
        accessibility_needs: Optional[List[str]] = None,
        medical_allergies: Optional[List[str]] = None,
        preferred_airlines: Optional[List[str]] = None,
        preferred_hotel_tier: Optional[str] = None,
        preferred_language: Optional[str] = None,
        travel_class_preference: Optional[str] = None,
        leisure_interests: Optional[List[str]] = None,
        immediate_context: Optional[str] = None,
    ) -> UserProfilePatch:
        """
        Create an explicit user preference patch for the agent graph.

        The tool converts newly identified user preferences into a structured
        UserProfilePatch. It does not directly modify persistent user profile
        data or session state.

        The graph/state reducer is responsible for validating, merging, and
        persisting the returned patch.

        Args:
            dietary_needs: Dietary requirements identified from the conversation.
            accessibility_needs: Accessibility requirements for travel or stay.
            medical_allergies: Known allergies relevant to planning.
            preferred_airlines: Preferred airline names or codes.
            preferred_hotel_tier: Preferred hotel category or tier.
            preferred_language: Preferred communication or service language.
            travel_class_preference: Preferred flight cabin class.
            leisure_interests: Leisure or activity preferences.
            immediate_context: Short-lived contextual preference for the current
                planning session.

        Returns:
            A UserProfilePatch containing the supplied preference updates.

        Important:
            Returning a patch does not itself persist the preferences.
        """
        logging.info(
            "🧠 Creating explicit user preference patch "
            "(env=%s)",
            config.environment,
        )

        patch = PreferencePatch(
            dietary_needs=dietary_needs,
            accessibility_needs=accessibility_needs,
            medical_allergies=medical_allergies,
            preferred_airlines=preferred_airlines,
            preferred_hotel_tier=preferred_hotel_tier,
            preferred_language=preferred_language,
            travel_class_preference=travel_class_preference,
            leisure_interests=leisure_interests,
            immediate_context=immediate_context,
        )

        return UserProfilePatch(
            preferences=patch,
        )

    return update_user_preferences
