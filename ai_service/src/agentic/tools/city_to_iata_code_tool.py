# ai_service/src/agentic/tools/city_to_iata_code_tool.py
from __future__ import annotations
import asyncio
import json
import urllib.request
from pathlib import Path
from typing import List, Optional
from langchain_core.tools import tool
from pydantic import Field
from ..config import AppConfig
from ..logger import logging
from ..models.common import AgenticBaseModel, DataProvenance, OperationStatus

AIRPORTS_JSON_URL = ("https://raw.githubusercontent.com/jbrooksuk/JSON-Airports/master/airports.json")

class AirportInfo(AgenticBaseModel):
    city_name: str
    airport_name: str
    iata_code: str
    country_code: str
    provenance: DataProvenance

class CityToIATACodeInput(AgenticBaseModel):
    city_name: str = Field(...,min_length=1,description="City name to convert into matching airport IATA codes.",)

class CityToIATACodeOutput(AgenticBaseModel):
    status: OperationStatus = OperationStatus.SUCCESS
    airports: List[AirportInfo] = Field(default_factory=list)
    message: str = "Airport lookup completed."
    error: Optional[str] = None

def _ensure_airport_cache_sync(cache_file: Path) -> None:
    if cache_file.exists():
        return

    logging.info("📥 Downloading airport database to %s", cache_file)
    cache_file.parent.mkdir(parents=True, exist_ok=True)

    # The network operation is intentionally isolated here so the async
    # tool can execute it through asyncio.to_thread().
    urllib.request.urlretrieve(AIRPORTS_JSON_URL, cache_file)
    logging.info("✅ Airport database cached.")

def _load_airports(cache_file: Path) -> list[dict]:
    if not cache_file.exists():
        return []

    with cache_file.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    return payload if isinstance(payload, list) else []

def _normalize(value: str) -> str:
    return " ".join(value.casefold().strip().split())

def _search_airport_cache(city_name: str,cache_file: Path,) -> List[AirportInfo]:
    airports_data = _load_airports(cache_file)
    search_term = _normalize(city_name)

    provenance = DataProvenance(
        source="Open-source Airports Database",
        source_url=AIRPORTS_JSON_URL,
        confidence_score=0.95,
        authority_score=0.85,
        is_mock_data=False,
    )

    exact: list[AirportInfo] = []
    partial: list[AirportInfo] = []

    for airport in airports_data:
        city = str(airport.get("city") or "").strip()
        iata = str(airport.get("iata") or "").strip()
        country = str(airport.get("country") or "").strip()

        if not city or not iata or iata == r"\N":
            continue

        item = AirportInfo(
            city_name=city,
            airport_name=str(airport.get("name") or "Unknown Airport"),
            iata_code=iata.upper(),
            country_code=country,
            provenance=provenance,
        )

        normalized_city = _normalize(city)

        if normalized_city == search_term:
            exact.append(item)
        elif search_term in normalized_city:
            partial.append(item)

    results = exact + partial

    # Remove duplicate IATA codes while retaining stable order
    deduplicated: list[AirportInfo] = []
    seen: set[str] = set()

    for airport in results:
        if airport.iata_code in seen:
            continue
        seen.add(airport.iata_code)
        deduplicated.append(airport)

        if len(deduplicated) >= 5:
            break

    return deduplicated

def create_city_to_iata_code_tool(config: AppConfig):
    """
    Create the airport IATA lookup tool used by the travel-planning agents.

    The factory binds the application configuration to a cached airport
    dataset and exposes the lookup operation as a LangChain structured tool.
    The tool identifies suitable airport IATA codes only; flight search,
    fare comparison, itinerary selection, and booking remain outside its
    responsibility.
    """

    cache_file = (config.storage.data_dir / "airports_offline_cache.json")

    @tool(
        "city_to_iata_code",
        args_schema=CityToIATACodeInput,
    )
    async def city_to_iata_code_converter(city_name: str,) -> CityToIATACodeOutput:
        """
        Convert a city name into one or more matching airport IATA codes.

        The tool searches a cached open airport dataset and returns matching
        airports together with provenance information.

        It performs airport identification only. It does not search flights,
        compare fares, select itineraries, or book flights.

        Args:
            city_name: City name to search for.

        Returns:
            A CityToIATACodeOutput containing up to five matching airports,
            their IATA codes, and provenance metadata.

        Important:
            The airport dataset is cached locally after the first retrieval.
            Exact city matches are preferred over partial matches.
        """
        logging.info("📍 IATA lookup: %s", city_name)

        try:
            await asyncio.to_thread(_ensure_airport_cache_sync,cache_file)

            airports = await asyncio.to_thread(_search_airport_cache,city_name,cache_file)

            if not airports:
                return CityToIATACodeOutput(
                    status=OperationStatus.PARTIAL,
                    airports=[],
                    message=f"No airports found for {city_name}.",
                )

            return CityToIATACodeOutput(
                status=OperationStatus.SUCCESS,
                airports=airports,
                message=(
                    f"Found {len(airports)} airport(s) "
                    f"for {city_name}."
                ),
            )

        except Exception as exc:
            logging.error(
                "❌ IATA lookup failed: %s",
                exc,
                exc_info=True,
            )

            return CityToIATACodeOutput(
                status=OperationStatus.FAILED,
                airports=[],
                message="Airport lookup failed.",
                error=str(exc),
            )

    return city_to_iata_code_converter
