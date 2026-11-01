# ai_service/src/agentic/tools/search_flights_tool.py
from __future__ import annotations
import asyncio
from datetime import datetime, timezone
from typing import Any, List, Optional
import requests
from langchain_core.tools import tool
from ..config import AppConfig
from ..logger import logging
from ..models.common import DataProvenance, Money, OperationStatus
from ..models.travel import (FlightOptionSummary,FlightSegmentSummary,SearchFlightsInput,SearchFlightsOutput,)

SKYSCANNER_HOST = "sky-scanner3.p.rapidapi.com"
SEARCH_URL = (f"https://{SKYSCANNER_HOST}/web/flights/search-one-way")
POLL_URL = (f"https://{SKYSCANNER_HOST}/web/flights/search-incomplete")

def _build_skyscanner_params(request: SearchFlightsInput,) -> dict[str, Any]:
    params: dict[str, Any] = {
        "placeIdFrom": f"{request.origin}-sky",
        "placeIdTo": f"{request.destination}-sky",
        "departDate": request.departure_date,
        "adults": str(request.adults),
        "cabinClass": request.travel_class,
        "currency": (request.currency_code or "USD").upper(),
    }

    if request.children:
        params["children"] = str(request.children)

    if request.infants:
        params["infants"] = str(request.infants)

    if request.return_date:
        params["returnDate"] = request.return_date

    if request.non_stop is not None:
        params["stops"] = "direct" if request.non_stop else "all"

    return params

async def _fetch_skyscanner_data(params: dict[str, Any],headers: dict[str, str],) -> dict[str, Any]:
    response = await asyncio.to_thread(
        requests.get,
        SEARCH_URL,
        headers=headers,
        params=params,
        timeout=15,
    )
    response.raise_for_status()
    payload = response.json()

    context = (payload.get("data", {}).get("context", {}))

    if context.get("status") == "incomplete":
        session_id = context.get("sessionId")

        if not session_id:
            return payload

        await asyncio.sleep(2)

        poll_response = await asyncio.to_thread(
            requests.get,
            POLL_URL,
            headers=headers,
            params={"sessionId": session_id},
            timeout=15,
        )
        poll_response.raise_for_status()
        payload = poll_response.json()

    return payload

def _parse_duration(minutes: Any) -> str:
    try:
        total_minutes = int(minutes or 0)
    except (TypeError, ValueError):
        total_minutes = 0

    hours, mins = divmod(max(total_minutes, 0), 60)

    if hours:
        return f"{hours}h {mins}m"

    return f"{mins}m"

def _parse_skyscanner_results(payload: dict[str, Any],request: SearchFlightsInput,) -> List[FlightOptionSummary]:
    itineraries = (payload.get("data", {}).get("itineraries", {}).get("results", []))

    results: list[FlightOptionSummary] = []

    provenance = DataProvenance(
        source="Skyscanner via RapidAPI",
        source_url="https://rapidapi.com/",
        confidence_score=0.9,
        authority_score=0.9,
        is_mock_data=False,
    )

    for item in itineraries:
        if len(results) >= request.max_results:
            break

        price = item.get("price") or {}
        raw_price = price.get("raw")

        # Never invent a price.
        money = None
        if raw_price is not None:
            try:
                money = Money(
                    amount=float(raw_price),
                    currency=(request.currency_code or "USD").upper(),
                )
            except (TypeError, ValueError):
                money = None

        legs = item.get("legs") or []
        leg = legs[0] if legs else {}

        stop_count = int(leg.get("stopCount") or 0)

        carriers = (leg.get("carriers") or {}).get("marketing") or []

        airline_names = ", ".join(
            str(carrier.get("name"))
            for carrier in carriers
            if carrier.get("name")
        )

        segments: list[FlightSegmentSummary] = []

        for segment in leg.get("segments") or []:
            segments.append(
                FlightSegmentSummary(
                    departure_iata=str(
                        segment.get("origin", {}).get("displayCode")
                        or segment.get("origin", {}).get("iata")
                        or request.origin
                    ),
                    arrival_iata=str(
                        segment.get("destination", {}).get("displayCode")
                        or segment.get("destination", {}).get("iata")
                        or request.destination
                    ),
                    departure_time=str(segment.get("departure") or ""),
                    arrival_time=str(segment.get("arrival") or ""),
                    duration=_parse_duration(segment.get("durationInMinutes")),
                    carrier_code=str(segment.get("carrier", {}).get("code") or ""),
                    number=str(segment.get("flightNumber") or ""),
                    number_of_stops=int(segment.get("stopCount") or 0),
                )
            )

        option_id = str(item.get("id") or f"{request.origin}-{request.destination}-{len(results)}")

        results.append(
            FlightOptionSummary(
                id=f"FLIGHT_{option_id}",
                total_cost=money,
                duration=_parse_duration(leg.get("durationInMinutes")),
                layovers_description=(
                    "Direct"
                    if stop_count == 0
                    else f"{stop_count} stop(s)"
                ),
                segments=segments,
                airline_names=(airline_names or "Unknown airline"),
                segments_summary=(f"{request.origin} → {request.destination}"),
                notes=(
                    "Live search result."
                    if money is not None
                    else "Live result; price unavailable."
                ),
                provenance=provenance,
            )
        )

    return results

def _apply_basic_filters(options: List[FlightOptionSummary],request: SearchFlightsInput,) -> List[FlightOptionSummary]:
    filtered = options

    if request.non_stop:
        filtered = [
            option
            for option in filtered
            if all(
                segment.number_of_stops == 0
                for segment in option.segments
            )
        ]

    if request.preferred_airlines:
        preferred = {
            item.casefold()
            for item in request.preferred_airlines
        }
        preferred_filtered = [
            option
            for option in filtered
            if any(
                airline.casefold() in preferred
                for airline in [option.airline_names]
            )
        ]

        # Preferences should narrow only when they produce matches
        if preferred_filtered:
            filtered = preferred_filtered

    return filtered[: request.max_results]

def create_search_flights_tool(config: AppConfig):
    """Factory for live flight search via Skyscanner/RapidAPI."""

    @tool(
        "search_flights_tool",
        args_schema=SearchFlightsInput,
    )
    async def search_flights(
        origin: str,
        destination: str,
        departure_date: str,
        return_date: Optional[str] = None,
        adults: int = 1,
        children: int = 0,
        infants: int = 0,
        travel_class: str = "ECONOMY",
        max_results: int = 5,
        non_stop: Optional[bool] = None,
        currency_code: Optional[str] = None,
        preferred_airlines: Optional[List[str]] = None,
        max_layover_duration: Optional[str] = None,
        earliest_departure_time: Optional[str] = None,
        latest_arrival_time: Optional[str] = None,
    ) -> SearchFlightsOutput:
        """
        Search live flight options for a specified route, date, and passenger
        configuration.

        The tool retrieves current flight search results through Skyscanner via
        RapidAPI and returns normalized flight options with prices, durations,
        segments, airlines, and provenance.

        It can apply basic non-stop and preferred-airline filtering.

        It does not book flights, guarantee fare availability, or make the final
        itinerary decision.

        Args:
            origin: Origin airport IATA code.
            destination: Destination airport IATA code.
            departure_date: Departure date in YYYY-MM-DD format.
            return_date: Optional return date for a round-trip search.
            adults: Number of adult passengers.
            children: Number of child passengers.
            infants: Number of infant passengers.
            travel_class: Requested cabin class.
            max_results: Maximum number of flight options to return.
            non_stop: Whether to restrict results to non-stop flights.
            currency_code: Currency used for returned prices.
            preferred_airlines: Optional preferred airline names or codes.
            max_layover_duration: Optional maximum layover-duration constraint.
            earliest_departure_time: Optional earliest departure-time constraint.
            latest_arrival_time: Optional latest arrival-time constraint.

        Returns:
            A SearchFlightsOutput containing normalized live flight options,
            prices when available, and provenance metadata.

        Important:
            Flight availability and pricing are external live data and may
            change. A search result is not a booking confirmation.
        """
        request = SearchFlightsInput(
            origin=origin,
            destination=destination,
            departure_date=departure_date,
            return_date=return_date,
            adults=adults,
            children=children,
            infants=infants,
            travel_class=travel_class,
            max_results=max_results,
            non_stop=non_stop,
            currency_code=currency_code,
            preferred_airlines=preferred_airlines or [],
            max_layover_duration=max_layover_duration,
            earliest_departure_time=earliest_departure_time,
            latest_arrival_time=latest_arrival_time,
        )

        logging.info(
            "✈️ Flight search %s → %s on %s (%s)",
            request.origin,
            request.destination,
            request.departure_date,
            request.travel_class,
        )

        try:
            departure = datetime.strptime(request.departure_date,"%Y-%m-%d").replace(tzinfo=timezone.utc)

            days_ahead = (departure - datetime.now(timezone.utc)).days

            if days_ahead > 330:
                return SearchFlightsOutput(
                    status=OperationStatus.BLOCKED,
                    flight_options=[],
                    message=(
                        "Flight search blocked because the requested "
                        "departure date is beyond the supported "
                        "airline schedule horizon."
                    ),
                    error=(
                        f"Requested date is approximately "
                        f"{days_ahead} days ahead."
                    ),
                )

        except ValueError as exc:
            return SearchFlightsOutput(
                status=OperationStatus.FAILED,
                flight_options=[],
                message="Invalid departure date.",
                error=str(exc),
            )

        api_key = config.api.rapid_api_key

        if not api_key:
            return SearchFlightsOutput(
                status=OperationStatus.FAILED,
                flight_options=[],
                message="Flight search configuration is incomplete.",
                error="RapidAPI key is missing.",
            )

        params = _build_skyscanner_params(request)

        cookie = config.api.skyscanner_cookie
        if cookie:
            params["cookie"] = cookie

        headers = {
            "X-RapidAPI-Key": api_key,
            "X-RapidAPI-Host": SKYSCANNER_HOST,
        }

        try:
            payload = await _fetch_skyscanner_data(params,headers)

            options = _parse_skyscanner_results(payload,request)
            options = _apply_basic_filters(options,request)

            if not options:
                return SearchFlightsOutput(
                    status=OperationStatus.PARTIAL,
                    flight_options=[],
                    message=(
                        f"No live flight options found for "
                        f"{request.origin} to {request.destination} "
                        f"on {request.departure_date}."
                    ),
                )

            return SearchFlightsOutput(
                status=OperationStatus.SUCCESS,
                flight_options=options,
                message=(
                    f"Retrieved {len(options)} live flight option(s)."
                ),
            )

        except requests.RequestException as exc:
            logging.error(
                "❌ Flight API request failed: %s",
                exc,
                exc_info=True,
            )
            return SearchFlightsOutput(
                status=OperationStatus.FAILED,
                flight_options=[],
                message="Flight provider is unavailable.",
                error=str(exc),
            )

        except Exception as exc:
            logging.error(
                "❌ Flight parsing failed: %s",
                exc,
                exc_info=True,
            )
            return SearchFlightsOutput(
                status=OperationStatus.FAILED,
                flight_options=[],
                message="Flight search failed.",
                error=str(exc),
            )

    return search_flights
