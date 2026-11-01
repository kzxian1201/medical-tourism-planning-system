# ai_service/src/agentic/tools/calculate_budget_tool.py
from __future__ import annotations
import logging
import re
from datetime import datetime
from typing import Any, Optional
from langchain_core.tools import tool
from ..config import AppConfig
from ..models.budget import (BudgetComponent,BudgetResult,CalculateBudgetInput,FinancialSummary)
from ..models.common import Money, MoneyRange, OperationStatus

logger = logging.getLogger(__name__)
ZERO_VALUES = {"","n/a","na","none","null","pending","unknown","contact for price","contact for pricing",}

def _safe_dump(value: Any) -> Any:
    if value is None:
        return None
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="python")
    if hasattr(value, "dict"):
        return value.dict()
    return value

def _get_value(obj: Any, key: str, default: Any = None) -> Any:
    safe_obj = _safe_dump(obj)
    if isinstance(safe_obj, dict):
        return safe_obj.get(key, default)
    return getattr(safe_obj, key, default)

def _parse_cost(value: Any) -> float:
    """Parse a legacy numeric/string cost deterministically."""
    if value is None or isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float)):
        return max(float(value), 0.0)

    text = str(value).strip().lower()
    if not text or text in ZERO_VALUES:
        return 0.0

    text = text.replace(",", "")
    matches = re.findall(r"\d+(?:\.\d+)?", text)
    if not matches:
        return 0.0

    numbers = [float(item) for item in matches]
    return max(sum(numbers) / len(numbers), 0.0)

def _extract_money(value: Any) -> tuple[float, str]:
    """Return an amount and currency from canonical or legacy values."""
    safe = _safe_dump(value)

    if isinstance(safe, dict):
        currency = str(safe.get("currency") or "USD").upper()

        if safe.get("amount") is not None:
            return _parse_cost(safe["amount"]), currency

        if safe.get("min") is not None or safe.get("max") is not None:
            minimum = _parse_cost(safe.get("min"))
            maximum = _parse_cost(safe.get("max"))
            if safe.get("min") is None:
                return maximum, currency
            if safe.get("max") is None:
                return minimum, currency
            return (minimum + maximum) / 2.0, currency

    return _parse_cost(safe), "USD"

def _get_trip_days(session_state: dict[str, Any], default_days: int) -> int:
    profile = _safe_dump(session_state.get("user_profile"))
    if not isinstance(profile, dict):
        return default_days

    current_trip = profile.get("current_trip")
    if not isinstance(current_trip, dict):
        return default_days

    departure = current_trip.get("departure_date")
    return_date = current_trip.get("return_date")
    if not departure or not return_date:
        return default_days

    try:
        departure_date = datetime.strptime(departure, "%Y-%m-%d")
        return_date_obj = datetime.strptime(return_date, "%Y-%m-%d")
    except (TypeError, ValueError):
        logger.warning("Invalid trip dates: departure=%s return=%s",departure,return_date)
        return default_days

    days = (return_date_obj - departure_date).days
    if days <= 0:
        logger.warning("Invalid trip duration: %s -> %s",departure,return_date)
        return default_days

    return days

def _calculate_accommodation_cost(accommodation: Any, days: int) -> tuple[float, str]:
    if accommodation is None:
        return 0.0, "USD"

    # Canonical AccommodationOption
    total_cost = _get_value(accommodation, "total_cost_estimate")
    if total_cost is not None:
        return _extract_money(total_cost)

    nightly = _get_value(accommodation, "cost_per_night")
    if nightly is not None:
        amount, currency = _extract_money(nightly)
        return amount * max(days, 0), currency

    # Legacy compatibility fields
    minimum = _parse_cost(_get_value(accommodation, "min_cost_per_night_usd"))
    maximum = _parse_cost(_get_value(accommodation, "max_cost_per_night_usd"))
    if minimum > 0 and maximum > 0:
        nightly_rate = (minimum + maximum) / 2.0
    else:
        nightly_rate = minimum or maximum
    return nightly_rate * max(days, 0), "USD"

def _calculate_logistics_cost(logistics: Any,daily_transport_cost: float,days: int,) -> tuple[float, str]:
    if logistics is None:
        return 0.0, "USD"

    pickup = _get_value(logistics, "airport_pick_up_details")
    transfer = _get_value(pickup, "estimated_cost_per_transfer")
    if transfer is not None:
        pickup_cost, currency = _extract_money(transfer)
    else:
        pickup_cost = _parse_cost(_get_value(pickup, "estimated_cost_per_transfer_usd"))
        currency = "USD"

    airport_transfer_cost = pickup_cost * 2.0
    daily_transport = max(daily_transport_cost, 0.0) * max(days, 0)
    return airport_transfer_cost + daily_transport, currency

def _extract_insurance_cost(logistics: Any) -> tuple[float, str]:
    services = _get_value(logistics,"additional_local_services_suggestions")
    if not services:
        return 0.0, "USD"

    if isinstance(services, list):
        for service in services:
            safe_service = _safe_dump(service)
            if not isinstance(safe_service, dict):
                continue
            for key in ("insurance_cost", "premium", "estimated_cost", "cost"):
                if key in safe_service:
                    amount, currency = _extract_money(safe_service[key])
                    if amount > 0:
                        return amount, currency

    text = str(services).lower()
    for pattern in (r"premium.*?\$?\s*(\d+(?:\.\d+)?)",r"insurance.*?\$?\s*(\d+(?:\.\d+)?)",):
        match = re.search(pattern, text)
        if match:
            return float(match.group(1)), "USD"
    return 0.0, "USD"

def _build_notes(medical_cost: float,flight_cost: float,accommodation_cost: float,logistics_cost: float,insurance_cost: float,days: int,) -> list[str]:
    notes = [f"Includes {days} days stay."]
    if medical_cost <= 0:
        notes.append("Medical cost pending quote.")
    if flight_cost <= 0:
        notes.append("Flight cost pending booking.")
    if accommodation_cost <= 0:
        notes.append("Accommodation cost unavailable.")
    if logistics_cost > 0:
        notes.append("Includes local transport estimate.")
    if insurance_cost > 0:
        notes.append("Includes estimated insurance cost.")
    return notes

def _component(name: str, amount: float, source: str, note: Optional[str] = None) -> BudgetComponent:
    return BudgetComponent(
        category=name,
        estimated_cost=Money(amount=round(max(amount, 0.0), 2), currency="USD"),
        source=source,
        notes=note,
    )

def create_calculate_budget_tool(config: AppConfig):
    """Deterministically calculate the canonical agentic budget result."""

    @tool(
        "calculate_budget_tool",
        args_schema=CalculateBudgetInput,
    )
    async def calculate_budget(session_state: dict) -> BudgetResult:
        """
        Calculate the current medical tourism trip budget from selected
        medical, flight, accommodation, logistics, and insurance costs.

        The tool deterministically aggregates costs already present in the
        session state and evaluates the result against the user's budget
        requirements when available.

        It does not search for prices, perform currency conversion, select
        travel options, or make financial decisions.

        Args:
            session_state: Current agent session state containing selected trip
                components and optional budget requirements.

        Returns:
            A BudgetResult containing cost components, estimated total,
            budget comparison, operation status, and any missing-cost or
            currency warnings.

        Important:
            Non-USD components are not converted automatically. The result is
            marked as partial when currency conversion is required.
        """
        try:
            medical_plan = session_state.get("final_selected_medical_plan")
            flight = session_state.get("final_selected_flight")
            accommodation = session_state.get("final_selected_accommodation")
            logistics = session_state.get("logistics_plan")
            days = _get_trip_days(session_state,config.domain.default_recovery_days,)

            medical_value = _get_value(medical_plan, "estimated_cost")
            if medical_value is not None:
                medical_cost, medical_currency = _extract_money(medical_value)
            else:
                medical_cost, medical_currency = _extract_money(_get_value(medical_plan, "estimated_cost_usd"))

            flight_value = _get_value(flight, "total_cost")
            flight_cost, flight_currency = _extract_money(flight_value)

            accommodation_cost, accommodation_currency = _calculate_accommodation_cost(accommodation,days)
            logistics_cost, logistics_currency = _calculate_logistics_cost(logistics,config.domain.local_transport_daily_cost_usd,days,)
            insurance_cost, insurance_currency = _extract_insurance_cost(logistics)

            currencies = {medical_currency,flight_currency,accommodation_currency,logistics_currency,insurance_currency}
            non_usd = sorted(currency for currency in currencies if currency != "USD")

            notes = _build_notes(medical_cost,flight_cost,accommodation_cost,logistics_cost,insurance_cost,days,)

            if non_usd:
                notes.append(
                    "Non-USD component(s) detected: "
                    + ", ".join(non_usd)
                    + ". Currency conversion is required before final budgeting."
                )
                return BudgetResult(
                    status=OperationStatus.PARTIAL,
                    financial_summary=FinancialSummary(
                        currency="USD",
                        components=[
                            _component("medical", medical_cost, "medical plan"),
                            _component("flight", flight_cost, "flight selection"),
                            _component("accommodation", accommodation_cost, "accommodation selection"),
                            _component("logistics", logistics_cost, "logistics plan"),
                            _component("insurance", insurance_cost, "logistics insurance estimate"),
                        ],
                        estimated_total=Money(amount=0.0, currency="USD"),
                        budget_range=None,
                        within_budget=None,
                        notes=notes,
                    ),
                    message="Budget calculation requires currency conversion.",
                    error=(
                        "Non-USD component currencies: "
                        + ", ".join(non_usd)
                    ),
                )

            total = (medical_cost+ flight_cost+ accommodation_cost+ logistics_cost+ insurance_cost)

            requirements = _safe_dump(session_state.get("requirements"))
            budget_value = (requirements.get("budget") if isinstance(requirements, dict) else None)
            budget_range = None
            within_budget = None
            if budget_value is not None:
                budget_range = MoneyRange(**_safe_dump(budget_value))
                if budget_range.currency == "USD":
                    within_budget = total <= budget_range.max

            missing = any(
                amount <= 0
                for amount in (medical_cost,flight_cost,accommodation_cost)
            )
            status = OperationStatus.PARTIAL if missing else OperationStatus.SUCCESS

            summary = FinancialSummary(
                currency="USD",
                components=[
                    _component("medical", medical_cost, "medical plan"),
                    _component("flight", flight_cost, "flight selection"),
                    _component("accommodation", accommodation_cost, "accommodation selection"),
                    _component("logistics", logistics_cost, "logistics plan"),
                    _component("insurance", insurance_cost, "logistics insurance estimate"),
                ],
                estimated_total=Money(
                    amount=round(total, 2),
                    currency="USD",
                ),
                budget_range=budget_range,
                within_budget=within_budget,
                notes=notes,
            )

            return BudgetResult(
                status=status,
                financial_summary=summary,
                message=(
                    "Budget calculation completed."
                    if status == OperationStatus.SUCCESS
                    else "Budget calculation completed with pending cost components."
                ),
            )

        except Exception as exc:
            logger.exception("Budget calculation failed.")
            return BudgetResult(
                status=OperationStatus.FAILED,
                financial_summary=FinancialSummary(),
                message="Budget calculation failed.",
                error=str(exc),
            )

    return calculate_budget