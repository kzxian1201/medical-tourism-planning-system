# ai_service/src/agentic/legacy/models.py
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

# Constants
PROVENANCE_DESCRIPTION = "Data provenance information for auditability."

# --- Amadeus API raw response models (for internal validation of raw API response) ---
class TravelerPricing(BaseModel):
    travelerId: str
    fareOption: str
    travelerType: str
    price: Dict[str, str]

class Segment(BaseModel):
    departure: Dict[str, Any]
    arrival: Dict[str, Any]
    carrierCode: str
    number: str
    duration: str
    id: str
    numberOfStops: int
    blacklistedInEU: Optional[bool] = None

class Itinerary(BaseModel):
    duration: str
    segments: List[Segment]

class Price(BaseModel):
    currency: str
    total: str
    base: str
    fees: Optional[List[Dict[str, str]]] = None
    grandTotal: Optional[str] = None

class FlightOffer(BaseModel):
    type: str
    id: str
    source: str
    instantTicketingRequired: bool
    nonHomogeneous: Optional[bool] = None
    oneWay: bool
    lastTicketingDate: str
    lastTicketingDateTime: str
    numberOfBookableSeats: int
    itineraries: List[Itinerary]
    price: Price
    pricingOptions: Dict[str, Any]
    validatingAirlineCodes: Optional[List[str]] = None
    travelerPricings: List[TravelerPricing]

class AmadeusFlightSearchResponse(BaseModel):
    data: List[FlightOffer]
    # Add meta and dictionaries if needed for full response parsing
    # meta: Optional[Dict[str, Any]] = None
    # dictionaries: Optional[Dict[str, Any]] = None

# --- Data Curator Agent Models ---
class CuratedData(BaseModel):
    items: List[Dict[str, Any]] = Field(description="A list of extracted entities (e.g., hospitals, clinics) containing their details.")

#  Compliance Guardrails Models
class InputGuardOutput(BaseModel):
    """Result of the Input Guardrail check."""
    is_safe: bool = Field(..., description="True if the request is safe and legal to process.")
    risk_category: Optional[str] = Field(None, description="E.g., 'Illegal Medical Procedure', 'Harassment', 'Political'.")
    reason: str = Field(..., description="Explanation of why it was flagged or passed.")
    sanitized_input: Optional[str] = Field(None, description="If input needed minor cleaning, this is the safe version.")

class OutputGuardOutput(BaseModel):
    """Result of the Output Guardrail check."""
    is_compliant: bool = Field(..., description="True if the output contains necessary disclaimers and avoids diagnosis.")
    missing_disclaimers: List[str] = Field(default_factory=list, description="List of missing required legal statements.")
    correction_needed: bool = Field(False, description="If True, the agent must regenerate the response.")

# Pydantic model for incoming request body
class NextStepRequest(BaseModel):
    user_input: str
    session_id: str
    status: Optional[str] = "active"
    current_stage: Optional[str] = "initial_query"
    chat_history: Optional[List[Any]] = []
    session_state: Optional[Dict[str, Any]] = {}

class AgentRequest(BaseModel):
    user_input: str
    chat_history: Optional[List[Dict[str, Any]]] = []
    session_state: Optional[Dict[str, Any]] = {}

class AgentResponse(BaseModel):
    message: str
    data: Any
    type: str
