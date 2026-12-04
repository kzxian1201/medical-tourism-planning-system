# ai_service/src/agentic/tools/currency_converter_tool.py
from __future__ import annotations
import json
import logging
from datetime import datetime, timezone
from typing import Any, Optional
from langchain_core.tools import tool
from ..config import AppConfig
from ..models import CurrencyConverterInput
from . import async_http

logger = logging.getLogger(__name__)

# Documented open-access endpoint (no key; attribution required; updates once per day; rate limited).
# Until 2026-12-04 the tool called the undocumented legacy v4 path, whose response asked callers to upgrade.
EXCHANGE_RATE_API = ("https://open.er-api.com/v6/latest/{base_currency}")
PROVIDER = "ExchangeRate-API (open access)"
ATTRIBUTION = "Rates By Exchange Rate API (https://www.exchangerate-api.com)"
# A rate older than this is reported as stale (the provider updates once per day).
STALE_AFTER_HOURS = 48
CURRENCY_CODE_LENGTH = 3
def _normalize_currency(value: str) -> str:
    return value.strip().upper()

def _validate_currency(value: str) -> bool:
    return (len(value) == CURRENCY_CODE_LENGTH and value.isalpha())

def _error_response(message: str) -> str:
    return json.dumps(
        {
            "success": False,
            "error": message,
        },
        ensure_ascii=False,
    )

def _rate_time(data: dict[str, Any]) -> Optional[datetime]:
    """The provider's own rate timestamp, or None when it does not state one (never invented)."""
    value = data.get("time_last_update_unix", data.get("time_last_updated"))
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc) if value is not None else None
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _provenance(data: Optional[dict[str, Any]], url: Optional[str]) -> dict[str, Any]:
    """Source, timestamps and freshness of a rate (2026-12-04 external-tool contract). Unknown stays None."""
    retrieved = datetime.now(timezone.utc)
    if data is None:
        return {"provider": "identity (same currency, no lookup)", "source_url": None, "attribution": None,
                "rate_timestamp_utc": None, "retrieved_at_utc": retrieved.isoformat(), "stale": False,
                "verification_status": "deterministic"}
    stamp = _rate_time(data)
    return {"provider": PROVIDER, "source_url": url, "attribution": ATTRIBUTION,
            "rate_timestamp_utc": stamp.isoformat() if stamp else None,
            "retrieved_at_utc": retrieved.isoformat(),
            "stale": None if stamp is None else (retrieved - stamp).total_seconds() > STALE_AFTER_HOURS * 3600,
            "verification_status": "external_unverified"}


def _success_response(*,amount: float,base_currency: str,target_currency: str,rate: float,
                      provenance: Optional[dict[str, Any]] = None) -> str:
    converted_amount = amount * rate

    return json.dumps(
        {
            "success": True,
            "base_currency": base_currency,
            "target_currency": target_currency,
            "amount": amount,
            "rate": rate,
            "converted_amount": round(converted_amount, 4),
            "display": (
                f"{amount:,.2f} "
                f"{base_currency} = "
                f"{converted_amount:,.2f} "
                f"{target_currency}"
            ),
            **(provenance or {}),
        },
        ensure_ascii=False,
    )

def create_currency_converter_tool(config: AppConfig):
    """
    Create the currency conversion tool for deterministic travel-budget
    calculations and monetary normalization across supported currencies.
    """

    @tool(
        "currency_converter",
        args_schema=CurrencyConverterInput,
    )
    async def currency_converter(amount: float,base_currency: str,target_currency: str) -> str:
        """
        Convert a monetary amount from one currency to another using live
        exchange-rate data.

        The tool retrieves the current exchange rate from the configured
        external exchange-rate service and calculates the converted amount.

        It performs currency conversion only. It does not calculate trip
        budgets, estimate medical costs, search prices, or make financial
        decisions.

        Args:
            amount: Non-negative monetary amount to convert.
            base_currency: Three-letter source currency code.
            target_currency: Three-letter target currency code.

        Returns:
            A JSON string containing the exchange rate, converted amount,
            currencies, and a human-readable conversion display.

        Important:
            Exchange rates are retrieved from an external live service and
            may change over time.
        """

        base = _normalize_currency(base_currency)
        target = _normalize_currency(target_currency)

        # Input validation
        if amount < 0:
            return _error_response("Amount cannot be negative.")

        if not _validate_currency(base):
            return _error_response(f"Invalid base currency: {base_currency}")

        if not _validate_currency(target):
            return _error_response(f"Invalid target currency: {target_currency}")

        # Same currency
        if base == target:
            return _success_response(
                amount=amount,
                base_currency=base,
                target_currency=target,
                rate=1.0,
                provenance=_provenance(None, None),
            )

        # API configuration
        url = EXCHANGE_RATE_API.format(base_currency=base)

        timeout = (10 if config.environment == "dev" else 5)

        logger.info(
            "Fetching exchange rate: %s -> %s",
            base,
            target,
        )

        try:
            # Async and cancellable, no transport retry (Wave 1B).
            response = await async_http.get(url, timeout=timeout)
            response.raise_for_status()

        except async_http.TimeoutException:
            logger.warning(
                "Currency API timeout: %s -> %s",
                base,
                target,
            )

            return _error_response("Currency exchange service timed out.")

        except async_http.HTTPError as exc:
            logger.exception(
                "Currency API request failed: %s",
                exc,
            )

            return _error_response("Currency exchange service is unavailable.")

        # Parse response
        try:
            data: dict[str, Any] = (response.json())

        except ValueError:
            logger.error("Currency API returned invalid JSON.")
            return _error_response("Currency exchange service returned invalid data.")

        if not isinstance(data, dict) or data.get("result", "success") != "success":
            logger.error("Currency API reported an error result.")
            return _error_response("Currency exchange service returned an error.")

        rates = data.get("rates")

        if not isinstance(rates, dict):
            logger.error("Currency API response missing rates.")
            return _error_response("Currency exchange service returned an invalid rate table.")

        rate = rates.get(target)

        if rate is None:
            return _error_response(f"Currency {target} is not supported.")

        try:
            rate = float(rate)

        except (TypeError, ValueError):
            logger.error(
                "Invalid exchange rate returned for %s: %r",
                target,
                rate,
            )

            return _error_response(f"Invalid exchange rate received for {target}.")

        if rate <= 0:
            logger.error(
                "Non-positive exchange rate for %s: %s",
                target,
                rate,
            )

            return _error_response(f"Invalid exchange rate received for {target}.")

        # Result
        logger.info(
            "Currency conversion successful: %.2f %s -> %s",
            amount,
            base,
            target,
        )

        return _success_response(
            amount=amount,
            base_currency=base,
            target_currency=target,
            rate=rate,
            provenance=_provenance(data, url),
        )

    return currency_converter