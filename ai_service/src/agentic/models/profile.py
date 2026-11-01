# ai_service/src/agentic/models/profile.py
from __future__ import annotations
from typing import Any, Dict, List, Optional
from pydantic import Field, model_validator
from .common import AgenticBaseModel

class UserPreferences(AgenticBaseModel):
    """
    Long-term user preferences.
    """
    dietary_needs: List[str] = Field(default_factory=list)
    accessibility_needs: List[str] = Field(default_factory=list)
    medical_allergies: List[str] = Field(default_factory=list)
    preferred_airlines: List[str] = Field(default_factory=list)
    preferred_hotel_tier: str = "Standard"
    preferred_language: str = "English"
    travel_class_preference: str = "Economy"
    leisure_interests: List[str] = Field(default_factory=list)
    immediate_context: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def normalize_inputs(cls,data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        data = dict(data)

        list_fields = ["dietary_needs","accessibility_needs","medical_allergies","preferred_airlines","leisure_interests"]

        for field_name in list_fields:
            value = data.get(field_name)

            if value is None:
                data[field_name] = []
            elif isinstance(value, str):
                if value.lower() in {"none","null","",}:
                    data[field_name] = []
                else:
                    data[field_name] = [
                        item.strip()
                        for item in value.split(",")
                        if item.strip()
                    ]
        return data

class PreferencePatch(AgenticBaseModel):
    """
    Explicit preference update contract.

    Semantics:

        None
            -> do not modify

        []
            -> explicitly clear

        non-empty list
            -> replace existing value
    """
    dietary_needs: Optional[List[str]] = None
    accessibility_needs: Optional[List[str]] = None
    medical_allergies: Optional[List[str]] = None
    preferred_airlines: Optional[List[str]] = None
    preferred_hotel_tier: Optional[str] = None
    preferred_language: Optional[str] = None
    travel_class_preference: Optional[str] = None
    leisure_interests: Optional[List[str]] = None
    immediate_context: Optional[str] = None

class TripContext(AgenticBaseModel):
    """
    Session-specific trip information.
    """
    origin_city: Optional[str] = None
    destination_country: Optional[str] = None
    medical_destination_city: Optional[str] = None
    departure_date: Optional[str] = None
    return_date: Optional[str] = None
    travel_date_flexibility: Optional[str] = None
    estimated_budget: Optional[Any] = None
    num_guests: int = Field(default=1,ge=1)
    medical_purpose: Optional[str] = None
    treatment_urgency: Optional[str] = None
    airport_pick_up_required: bool = False
    sim_card_needed: bool = False
    visa_assistance_required: bool = False

class TripPatch(AgenticBaseModel):
    """
    Explicit update contract for trip state.
    """
    origin_city: Optional[str] = None
    destination_country: Optional[str] = None
    medical_destination_city: Optional[str] = None
    departure_date: Optional[str] = None
    return_date: Optional[str] = None
    travel_date_flexibility: Optional[str] = None
    estimated_budget: Optional[Any] = None
    num_guests: Optional[int] = Field(default=None,ge=1)
    medical_purpose: Optional[str] = None
    treatment_urgency: Optional[str] = None
    airport_pick_up_required: Optional[bool] = None
    sim_card_needed: Optional[bool] = None
    visa_assistance_required: Optional[bool] = None

class UserProfilePatch(AgenticBaseModel):
    """
    Deterministic update object.

    Agents produce this.
    State reducer consumes this.
    """
    preferences: Optional[PreferencePatch] = None
    current_trip: Optional[TripPatch] = None

class UserProfile(AgenticBaseModel):
    """
    Single source of truth for user identity,
    long-term preferences and current trip context.
    """
    user_id: str
    session_id: str
    name: str = "Guest"
    nationality: str = "Unknown"
    age: Optional[int] = Field(default=None,ge=0)
    is_new_user: bool = False
    preferences: UserPreferences = Field(default_factory=UserPreferences)
    current_trip: Optional[TripContext] = None
    medical_history: List[str] = Field(default_factory=list)
    past_trips: List[Dict[str, Any]] = Field(default_factory=list)
    planner_feedback: str = ""

    @classmethod
    def from_legacy(cls,data: Dict[str, Any]) -> "UserProfile":
        data = dict(data)
        user_id = (data.get("user_id") or "unknown_user")
        session_id = (data.get("session_id") or data.get("thread_id") or user_id or "default_session")
        raw_preferences = data.get("preferences",{},)

        if not isinstance(raw_preferences,dict):
            raw_preferences = {}

        def first_value(*values: Any,default: Any = None) -> Any:
            for value in values:
                if value is not None:
                    return value
            return default

        preferences = UserPreferences(
            dietary_needs=first_value(raw_preferences.get("dietary_needs"),data.get("dietary_needs"),default=[]),
            accessibility_needs=first_value(raw_preferences.get("accessibility_needs"),data.get("accessibility_needs"),default=[]),
            medical_allergies=first_value(raw_preferences.get("medical_allergies"),data.get("medical_allergies"),default=[]),
            preferred_airlines=first_value(raw_preferences.get("preferred_airlines"),data.get("preferred_airlines"),default=[]),
            preferred_hotel_tier=first_value(raw_preferences.get("preferred_hotel_tier"),data.get("preferred_hotel_tier"),default="Standard"),
            preferred_language=first_value(raw_preferences.get("preferred_language"),data.get("preferred_language"),default="English"),
            travel_class_preference=first_value(raw_preferences.get("travel_class_preference"),data.get("travel_class_preference"),default="Economy"),
            leisure_interests=first_value(raw_preferences.get("leisure_interests"),data.get("leisure_interests"),default=[]),
            immediate_context=first_value(raw_preferences.get("immediate_context"),data.get("immediate_context"),default=None),
        )

        current_trip = data.get("current_trip")

        if current_trip is None:
            current_trip = {}

            field_mapping = {
                "origin_city": ["origin_city","originCity"],
                "destination_country": ["destination_country","destinationCountry"],
                "medical_destination_city": ["medical_destination_city","medicalDestinationCity"],
                "medical_purpose": ["medical_purpose","medicalPurpose"],
                "departure_date": ["departure_date","departureDate"],
                "return_date": ["return_date","returnDate"],
                "travel_date_flexibility": ["travel_date_flexibility","travelDateFlexibility"],
                "estimated_budget": ["estimated_budget","estimated_budget_usd","estimatedBudget"],
                "treatment_urgency": ["treatment_urgency","treatmentUrgency"],
                "airport_pick_up_required": ["airport_pick_up_required","airportPickupRequired"],
                "sim_card_needed": ["sim_card_needed","simCardNeeded"],
                "visa_assistance_required": ["visa_assistance_required","visaAssistanceRequired"],
                "num_guests": ["num_guests","numGuests","accompanying_guests","accompanyingGuests"],
            }

            for target, sources in field_mapping.items():
                for source in sources:
                    if data.get(source) is not None:
                        current_trip[target] = data[source]
                        break

        return cls(
            user_id=user_id,
            session_id=session_id,
            name=data.get("name","Guest"),
            nationality=data.get("nationality","Unknown"),
            age=data.get("age"),
            is_new_user=data.get("is_new_user", False),
            preferences=preferences,
            current_trip=(TripContext(**current_trip) if current_trip else None),
            medical_history=data.get("medical_history",[]),
            past_trips=data.get("past_trips",[]),
            planner_feedback=data.get("planner_feedback",""),
        )