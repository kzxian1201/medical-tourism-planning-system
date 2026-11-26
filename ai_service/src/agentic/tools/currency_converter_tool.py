# ai_service/src/agentic/tools/currency_converter_tool.py
from __future__ import annotations
import json
import logging
from typing import Any
from langchain_core.tools import tool
from ..config import AppConfig
from ..models import CurrencyConverterInput
from . import async_http

logger = logging.getLogger(__name__)

EXCHANGE_RATE_API = ("https://api.exchangerate-api.com/v4/latest/{base_currency}")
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

def _success_response(*,amount: float,base_currency: str,target_currency: str,rate: float) -> str:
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
        )

    return currency_converter