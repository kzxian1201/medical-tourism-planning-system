# ai_service/src/agentic/tools/city_to_iata_code_tool.py
from __future__ import annotations
import asyncio
import json
import os
from pathlib import Path
from uuid import uuid4
from typing import List, Optional
from langchain_core.tools import tool
from pydantic import Field
from ..config import AppConfig
from ..logger import logging
from ..models.common import AgenticBaseModel, DataProvenance, OperationStatus
from . import async_http

AIRPORTS_JSON_URL = ("https://raw.githubusercontent.com/jbrooksuk/JSON-Airports/master/airports.json")
DOWNLOAD_TIMEOUT_SECONDS = 30.0

# Caches already checked in this process, keyed by (path, mtime_ns, size), so the
# file is parsed for validation once, not on every lookup.
_VALID_CACHES: set[tuple] = set()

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

def _cache_signature(cache_file: Path) -> Optional[tuple]:
    try:
        stat = cache_file.stat()
    except OSError:
        return None
    return (str(cache_file), stat.st_mtime_ns, stat.st_size)


def _cache_is_valid(cache_file: Path) -> bool:
    """True only for a readable file holding a JSON list (a partial or corrupt file is not valid)."""
    signature = _cache_signature(cache_file)
    if signature is None:
        return False
    if signature in _VALID_CACHES:
        return True
    try:
        with cache_file.open("r", encoding="utf-8") as handle:
            valid = isinstance(json.load(handle), list)
    except (OSError, ValueError):
        valid = False
    if valid:
        _VALID_CACHES.add(signature)
    return valid


async def _download_airport_database() -> bytes:
    """Download and validate the airport database. Never writes anything.

    Async and cancellable (Wave 1B helper, no transport retry), with an explicit
    timeout. Raises on an HTTP error status, invalid JSON, or a top level that is
    not a list.
    """
    response = await async_http.get(AIRPORTS_JSON_URL, timeout=DOWNLOAD_TIMEOUT_SECONDS)
    response.raise_for_status()
    if not isinstance(response.json(), list):
        raise ValueError("The airport database is not a JSON list.")
    return response.content


def _write_cache_atomically(cache_file: Path, content: bytes) -> None:
    """Write to a temporary file in the same directory, then replace the cache in one step.

    A failure leaves the previous cache (or none) in place, never a partial file
    under the cache name; the temporary file is removed.
    """
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    temporary = cache_file.with_name(f".{cache_file.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_bytes(content)
        os.replace(temporary, cache_file)
    finally:
        if temporary.exists():
            temporary.unlink()


async def _ensure_airport_cache(cache_file: Path) -> None:
    """Make sure a valid cache exists, downloading it on a miss or when the file is corrupt."""
    if await asyncio.to_thread(_cache_is_valid, cache_file):
        return
    if cache_file.exists():
        logging.warning("⚠️ Airport cache at %s is unreadable; downloading it again.", cache_file)
    logging.info("📥 Downloading airport database to %s", cache_file)
    content = await _download_airport_database()
    # Validated content only, and nothing is awaited between here and the replace,
    # so a cancelled download never touches the cache.
    _write_cache_atomically(cache_file, content)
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
            await _ensure_airport_cache(cache_file)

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
