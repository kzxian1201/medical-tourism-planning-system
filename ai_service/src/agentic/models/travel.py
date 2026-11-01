# ai_service/src/agentic/models/travel.py
from __future__ import annotations
import re
from datetime import date
from typing import Any, List, Optional
from pydantic import Field, field_validator, model_validator
from .common import (AgenticBaseModel, DataProvenance, Money, OperationStatus)
from .evidence import Evidence

class FlightSegmentSummary(AgenticBaseModel):
    departure_iata: str
    arrival_iata: str
    departure_time: str
    arrival_time: str
    duration: str
    carrier_code: str
    number: str
    number_of_stops: int = Field(default=0, ge=0)

class FlightOptionSummary(AgenticBaseModel):
    id: str
    total_cost: Optional[Money] = None
    duration: str
    layovers_description: Optional[str] = None
    segments: List[FlightSegmentSummary] = Field(default_factory=list)
    airline_names: str = ""
    segments_summary: str = ""
    notes: Optional[str] = None
    provenance: Optional[DataProvenance] = None

class SearchFlightsInput(AgenticBaseModel):
    origin: str
    destination: str
    departure_date: str
    return_date: Optional[str] = None
    adults: int = Field(default=1, ge=1)
    children: int = Field(default=0, ge=0)
    infants: int = Field(default=0, ge=0)
    travel_class: str = "ECONOMY"
    max_results: int = Field(default=5, ge=1)
    non_stop: Optional[bool] = None
    currency_code: Optional[str] = None
    preferred_airlines: List[str] = Field(default_factory=list)
    max_layover_duration: Optional[str] = None
    earliest_departure_time: Optional[str] = None
    latest_arrival_time: Optional[str] = None

    @field_validator(
        "departure_date",
        "return_date",
        mode="before",
    )
    @classmethod
    def validate_date_format(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None

        if not isinstance(value, str):
            raise ValueError("Date must be a string in YYYY-MM-DD format.")

        if not re.fullmatch(r"^\d{4}-\d{2}-\d{2}$", value):
            raise ValueError("Date must be in YYYY-MM-DD format.")

        try:
            date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("Invalid calendar date.") from exc
        return value

    @model_validator(mode="after")
    def validate_date_range(self) -> "SearchFlightsInput":
        if (self.return_date is not None and self.departure_date > self.return_date):
            raise ValueError(
                "Return date cannot be earlier "
                "than departure date."
            )
        return self

    @field_validator(
        "travel_class",
        mode="before",
    )
    @classmethod
    def validate_travel_class(cls, value: str) -> str:

        value = value.upper()
        allowed = {"ECONOMY", "PREMIUM_ECONOMY", "BUSINESS", "FIRST"}

        if value not in allowed:
            raise ValueError("Invalid travel class.")
        return value

class SearchFlightsOutput(AgenticBaseModel):
    status: OperationStatus = OperationStatus.SUCCESS
    flight_options: List[FlightOptionSummary] = Field(default_factory=list)
    message: str = "Search completed."
    error: Optional[str] = None

class FlightExtraction(AgenticBaseModel):
    flights: List[FlightOptionSummary] = Field(default_factory=list)

class AccommodationOption(AgenticBaseModel):
    id: str
    name: str
    location: str
    country: str
    city: str
    cost_per_night: Optional[Money] = None
    total_cost_estimate: Optional[Money] = None
    accessibility_features: List[str] = Field(default_factory=list)
    availability: str = "Unknown"
    contact_info: Optional[str] = None
    booking_link: Optional[str] = None
    notes: str = ""
    nearby_landmarks: List[str] = Field(default_factory=list,)
    image_url: Optional[str] = None
    star_rating: Optional[int] = Field(default=None,ge=1,le=5)
    accommodation_type: Optional[str] = None
    with_kitchen: bool = False
    pet_friendly: bool = False
    provenance: Optional[DataProvenance] = None

class AccessibleAccommodationInput(AgenticBaseModel):
    destination_city: str
    destination_country: str
    check_in_date: str
    check_out_date: str
    num_guests: int = Field(default=1,ge=1)
    accommodation_type: List[str] = Field(default_factory=list,)
    accessibility_needs: List[str] = Field(default_factory=list,)
    nearby_landmarks: Optional[str] = None
    star_rating_min: Optional[int] = Field(default=None, ge=1,le=5)
    star_rating_max: Optional[int] = Field(default=None, ge=1, le=5)
    with_kitchen_req: Optional[bool] = None
    pet_friendly_req: Optional[bool] = None

    @model_validator(mode="after")
    def validate_star_range(self) -> "AccessibleAccommodationInput":
        if (self.star_rating_min is not None and self.star_rating_max is not None and self.star_rating_min > self.star_rating_max):
            raise ValueError("Minimum star rating cannot exceed maximum.")
        return self

class AccessibleAccommodationOutput(AgenticBaseModel):
    status: OperationStatus = OperationStatus.SUCCESS
    accommodation_options: List[AccommodationOption] = Field(default_factory=list)
    message: str = "Search completed."
    error: Optional[str] = None

class WeatherData(AgenticBaseModel):
    city: str
    date_range: str
    temperature_range: str
    precipitation_probability: str
    condition: str
    weather_advice: str

class TravelArrangementInput(AgenticBaseModel):
    departure_city: str
    estimated_return_date: str
    flight_preferences: List[str] = Field(default_factory=list)
    accommodation_requirements: List[str] = Field(default_factory=list)
    star_rating_min: Optional[int] = Field(default=None,ge=1,le=5)
    star_rating_max: Optional[int] = Field(default=None,ge=1,le=5)
    accessibility_needs: List[str] = Field(default_factory=list)
    nearby_landmarks: Optional[str] = None
    with_kitchen_req: Optional[bool] = None
    pet_friendly_req: Optional[bool] = None
    visa_assistance_needed: bool = False
    visa_information_from_medical_plan: Optional[Any] = None
    medical_destination_city: str
    medical_destination_country: str
    check_in_date: str
    check_out_date: str
    num_guests: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def validate_star_range(self) -> "TravelArrangementInput":
        if (self.star_rating_min is not None and self.star_rating_max is not None and self.star_rating_min > self.star_rating_max):
            raise ValueError("Minimum star rating cannot exceed maximum.")
        return self

class TravelArrangementOutput(AgenticBaseModel):
    status: OperationStatus = OperationStatus.SUCCESS
    medical_destination_city: Optional[str] = None
    flight_suggestions: List[FlightOptionSummary] = Field(default_factory=list)
    accommodation_suggestions: List[AccommodationOption] = Field(default_factory=list)
    weather_info: Optional[WeatherData] = None
    visa_assistance_flag: bool = False
    visa_information: Optional[Any] = None
    message: str = "Travel arrangements planned."
    error: Optional[str] = None
    evidence: List[Evidence] = Field(default_factory=list)

class TravelArrangementLLMOutput(AgenticBaseModel):
    flight_suggestions: List[FlightOptionSummary] = Field(default_factory=list)
    accommodation_suggestions: List[AccommodationOption] = Field(default_factory=list)
