# ai_service/src/agentic/tools/get_weather_data_tool.py
from __future__ import annotations
from datetime import date as date_type
from typing import Any, Dict, Optional
from langchain_core.tools import tool
from pydantic import Field
from ..config import AppConfig
from ..logger import logging
from ..models.common import AgenticBaseModel, DataProvenance, OperationStatus
from ..models.travel import WeatherData
from . import async_http

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

class GetWeatherDataInput(AgenticBaseModel):
    destination: str = Field(
        ...,
        min_length=1,
        description="Destination city or place for which weather is requested.",
    )
    date: str = Field(
        ...,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="Exact requested date in YYYY-MM-DD format.",
    )

class GetWeatherDataOutput(AgenticBaseModel):
    status: OperationStatus = OperationStatus.SUCCESS
    weather_data: Dict[str, Any] = Field(default_factory=dict)
    weather_summary: Optional[WeatherData] = None
    provenance: Optional[DataProvenance] = None
    message: str = "Weather retrieval completed."
    error: Optional[str] = None

def _validate_requested_date(value: str) -> None:
    date_type.fromisoformat(value)

async def _geocode(destination: str) -> dict:
    # Async and cancellable, no transport retry (Wave 1B).
    response = await async_http.get(
        GEO_URL,
        params={
            "name": destination,
            "count": 1,
            "language": "en",
            "format": "json",
        },
        timeout=10,
    )
    response.raise_for_status()

    results = response.json().get("results") or []

    if not results:
        raise ValueError(f"Could not locate destination: {destination}")

    return results[0]

async def _fetch_weather(latitude: float,longitude: float,requested_date: str) -> dict:
    response = await async_http.get(
        WEATHER_URL,
        params={
            "latitude": latitude,
            "longitude": longitude,
            "daily": (
                "temperature_2m_max,"
                "temperature_2m_min,"
                "precipitation_probability_max,"
                "rain_sum,"
                "weather_code"
            ),
            "timezone": "auto",
            "start_date": requested_date,
            "end_date": requested_date,
        },
        timeout=10,
    )
    response.raise_for_status()
    return response.json()

def _weather_code_to_condition(code: Any) -> str:
    try:
        code = int(code)
    except (TypeError, ValueError):
        return "Unknown"

    if code == 0:
        return "Clear"
    if code in {1, 2, 3}:
        return "Partly cloudy / cloudy"
    if code in {45, 48}:
        return "Fog"
    if code in {51, 53, 55, 56, 57}:
        return "Drizzle"
    if code in {61, 63, 65, 66, 67, 80, 81, 82}:
        return "Rain"
    if code in {71, 73, 75, 77, 85, 86}:
        return "Snow"
    if code in {95, 96, 99}:
        return "Thunderstorm"

    return "Unknown"

def create_get_weather_data_tool(config: AppConfig):
    """
    Create the weather retrieval tool for obtaining destination weather
    information used by medical-tourism travel planning and risk assessment.
    """
    @tool(
        "get_weather_data",
        args_schema=GetWeatherDataInput,
    )
    async def get_weather_data(destination: str,date: str) -> GetWeatherDataOutput:
        """
        Retrieve weather information for an exact destination and date.

        The tool geocodes the requested destination and retrieves weather data
        for the exact requested date from Open-Meteo.

        It does not choose destinations, change the requested date, select
        travel dates, or return an arbitrary forecast window.

        Args:
            destination: Destination city or place name to geocode.
            date: Requested date in YYYY-MM-DD format.

        Returns:
            A GetWeatherDataOutput containing temperature, precipitation,
            weather condition, travel advice, location information, and
            provenance metadata.

        Important:
            Weather availability depends on the provider's forecast horizon.
            The tool does not substitute another date when the requested date
            is unavailable.
        """
        logging.info(
            "🌦️ Weather lookup: %s on %s",
            destination,
            date,
        )

        try:
            _validate_requested_date(date)

            location = await _geocode(destination)

            latitude = float(location["latitude"])
            longitude = float(location["longitude"])

            payload = await _fetch_weather(latitude,longitude,date)

            daily = payload.get("daily") or {}
            dates = daily.get("time") or []

            if date not in dates:
                return GetWeatherDataOutput(
                    status=OperationStatus.PARTIAL,
                    weather_data={},
                    message=(
                        "Weather provider did not return the "
                        "requested date."
                    ),
                    error=f"No forecast available for {date}.",
                )

            index = dates.index(date)

            def value(key: str, default: Any = None) -> Any:
                values = daily.get(key) or []
                return (
                    values[index]
                    if index < len(values)
                    else default
                )

            max_temp = value("temperature_2m_max")
            min_temp = value("temperature_2m_min")
            rain_probability = value("precipitation_probability_max",0)
            rain_sum = value("rain_sum", 0)
            weather_code = value("weather_code")

            condition = _weather_code_to_condition(weather_code)

            weather_summary = WeatherData(
                city=str(
                    location.get("name")
                    or destination
                ),
                date_range=date,
                temperature_range=(
                    f"{min_temp}°C - {max_temp}°C"
                ),
                precipitation_probability=(
                    f"{rain_probability}%"
                ),
                condition=condition,
                weather_advice=(
                    "Allow extra travel time and consider "
                    "weather protection."
                    if float(rain_probability or 0) >= 50
                    else "Weather conditions appear generally suitable "
                        "for normal travel."
                ),
            )

            provenance = DataProvenance(
                source="Open-Meteo",
                source_url="https://open-meteo.com/",
                confidence_score=0.95,
                authority_score=0.9,
                is_mock_data=False,
            )

            return GetWeatherDataOutput(
                status=OperationStatus.SUCCESS,
                weather_data={
                    "location": {
                        "name": location.get("name"),
                        "country": location.get("country"),
                        "latitude": latitude,
                        "longitude": longitude,
                    },
                    "date": date,
                    "temperature_min_c": min_temp,
                    "temperature_max_c": max_temp,
                    "precipitation_probability_percent": rain_probability,
                    "rain_sum_mm": rain_sum,
                    "weather_code": weather_code,
                    "condition": condition,
                },
                weather_summary=weather_summary,
                provenance=provenance,
                message=(
                    f"Weather retrieved for "
                    f"{location.get('name', destination)} on {date}."
                ),
            )

        except ValueError as exc:
            return GetWeatherDataOutput(
                status=OperationStatus.FAILED,
                weather_data={},
                message="Invalid weather request.",
                error=str(exc),
            )

        except async_http.HTTPError as exc:
            # 2026-12-06: an HTTP error from the provider is expected (e.g. 400 for a date outside the forecast
            # window): one line, no traceback, no request URL. Unexpected exceptions below keep their traceback.
            status = getattr(getattr(exc, "response", None), "status_code", None)
            logging.warning("Weather provider request failed: %s", f"HTTP {status}" if status else type(exc).__name__)
            return GetWeatherDataOutput(
                status=OperationStatus.FAILED,
                weather_data={},
                message=("No forecast is available for that date or place." if status == 400
                         else "Weather provider is unavailable."),
                error=f"Weather provider returned HTTP {status}." if status else str(exc),
            )

        except Exception as exc:
            logging.error(
                "❌ Weather tool failed: %s",
                exc,
                exc_info=True,
            )
            return GetWeatherDataOutput(
                status=OperationStatus.FAILED,
                weather_data={},
                message="Weather retrieval failed.",
                error=str(exc),
            )

    return get_weather_data
