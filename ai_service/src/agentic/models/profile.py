# ai_service/src/agentic/models/profile.py
from __future__ import annotations
import re
from datetime import date
from typing import Any, Dict, List, Optional
from pydantic import Field, field_validator, model_validator
from .common import AgenticBaseModel

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def parse_treatment_date(value: Any) -> Optional[str]:
    """A user-entered treatment date as "YYYY-MM-DD", or None when not given.

    None, "" and whitespace mean the user did not give one. Anything else must
    be a real calendar date written as YYYY-MM-DD; otherwise ValueError. No
    date is ever invented or derived from other dates.
    """
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Treatment date must be a date written as YYYY-MM-DD.")
    text = value.strip()
    if not text:
        return None
    if not _ISO_DATE.fullmatch(text):
        raise ValueError(f"Treatment date '{text}' must be written as YYYY-MM-DD.")
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise ValueError(f"Treatment date '{text}' is not a real calendar date.") from None

def _as_list(value: Any) -> List[str]:
    """The profile form stores free text ("Asthma, Hypertension"); the model wants a list."""
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return list(value or [])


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
    # Entered and confirmed by the user on the profile form (YYYY-MM-DD).
    # None means not given; it is never defaulted or inferred. Deliberately
    # absent from TripPatch, so agent output cannot set or change it.
    treatment_date: Optional[str] = None
    travel_date_flexibility: Optional[str] = None
    estimated_budget: Optional[Any] = None
    # Everyone travelling, patient included. Older payloads send the number of
    # companions instead; see travellers_from_companions().
    num_guests: int = Field(default=1,ge=1)
    medical_purpose: Optional[str] = None
    treatment_urgency: Optional[str] = None
    airport_pick_up_required: bool = False
    sim_card_needed: bool = False
    visa_assistance_required: bool = False

    @field_validator("treatment_date", mode="before")
    @classmethod
    def _validate_treatment_date(cls, value: Any) -> Optional[str]:
        return parse_treatment_date(value)

def travellers_from_companions(companions: Any) -> int:
    """Party size from a companion count ("2", 2, None -> 3, 3, 1)."""
    try:
        return 1 + max(int(companions or 0), 0)
    except (TypeError, ValueError):
        return 1


# camelCase keys the frontend has stored in Firestore over time.
_PREFERENCE_ALIASES = {
    "dietary_needs": "dietaryNeeds",
    "accessibility_needs": "accessibilityNeeds",
    "medical_allergies": "medicalAllergies",
    "preferred_airlines": "preferredAirlines",
    "preferred_hotel_tier": "preferredHotelTier",
    "preferred_language": "preferredLanguage",
    "travel_class_preference": "travelClassPreference",
    "leisure_interests": "leisureInterests",
    "immediate_context": "immediateContext",
}


class TripPatch(AgenticBaseModel):
    """
    Explicit update contract for trip state.

    departure_date, return_date and treatment_date are deliberately absent:
    they are the user's recovery evidence (S6-B1), so agent output cannot set,
    change or clear them. origin_city is absent for the same reason: it is
    user-entered on the profile page and is the verifier's departure evidence,
    so agents may read it but never change it (owner decision 2026-11-13).
    destination_country and medical_destination_city are absent too (owner
    principle "User Intent Sovereignty", 2026-11-14): an agent may suggest
    another destination in its answer, but it cannot set, change or clear the
    user's destination.
    Extra fields are ignored, so a patch carrying any of them simply drops them.
    """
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

        defaults = UserPreferences()
        preferences = UserPreferences(**{
            # camelCase first: it is what the profile page writes today, while
            # snake_case copies in older Firestore documents may be stale.
            name: first_value(
                raw_preferences.get(camel),
                raw_preferences.get(name),
                data.get(camel),
                data.get(name),
                default=getattr(defaults, name),
            )
            for name, camel in _PREFERENCE_ALIASES.items()
        })

        current_trip = data.get("current_trip")

        if current_trip is None:
            current_trip = {}

            field_mapping = {
                "origin_city": ["originCity","origin_city"],
                "destination_country": ["destinationCountry","destination_country"],
                "medical_destination_city": ["medicalDestinationCity","medical_destination_city"],
                "medical_purpose": ["medicalPurpose","medical_purpose"],
                "departure_date": ["departureDate","departure_date"],
                "return_date": ["returnDate","return_date"],
                "treatment_date": ["treatmentDate","treatment_date"],
                "travel_date_flexibility": ["travelDateFlexibility","travel_date_flexibility"],
                "estimated_budget": ["estimatedBudget","estimated_budget","estimated_budget_usd"],
                "treatment_urgency": ["treatmentUrgency","treatment_urgency"],
                "airport_pick_up_required": ["airportPickupRequired","airport_pick_up_required"],
                "sim_card_needed": ["simCardNeeded","sim_card_needed"],
                "visa_assistance_required": ["visaAssistanceRequired","visa_assistance_required"],
                "num_guests": ["numGuests","num_guests"],
            }

            for target, sources in field_mapping.items():
                for source in sources:
                    if data.get(source) is not None:
                        current_trip[target] = data[source]
                        break

            if "num_guests" not in current_trip:
                for source in ("accompanying_guests", "accompanyingGuests", "accompanyingGuestsCount"):
                    if data.get(source) is not None:
                        current_trip["num_guests"] = travellers_from_companions(data[source])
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
            medical_history=_as_list(first_value(data.get("medical_history"), data.get("medicalHistory"), default=[])),
            past_trips=data.get("past_trips",[]),
            planner_feedback=data.get("planner_feedback",""),
        )