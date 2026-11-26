# ai_service/src/agentic/tools/insurance_quote_tool.py
from __future__ import annotations
from typing import Optional
from langchain_core.tools import tool
from pydantic import Field
from ..config import AppConfig
from ..logger import logging
from ..models.common import (AgenticBaseModel,DataProvenance,Money,OperationStatus,)

class InsuranceInput(AgenticBaseModel):
    duration_days: int = Field(...,ge=1,description="Number of travel days for the insurance planning estimate.")
    destination: str = Field(...,min_length=1,description="Trip destination used to calculate the planning estimate.")

class InsuranceQuoteOutput(AgenticBaseModel):
    status: OperationStatus = OperationStatus.SUCCESS
    estimate: Optional[Money] = None
    coverage_summary: str = ""
    provider_status: str = "ESTIMATE_ONLY"
    provenance: Optional[DataProvenance] = None
    message: str = "Insurance estimate generated."
    error: Optional[str] = None

def create_insurance_quote_tool(config: AppConfig):
    """
    Create the insurance quotation tool for deterministic travel insurance
    estimation based on trip duration and configured coverage assumptions.
    """
    @tool(
        "get_travel_medical_insurance",
        args_schema=InsuranceInput,
    )
    async def get_travel_medical_insurance(duration_days: int,destination: str,) -> InsuranceQuoteOutput:
        """
        Generate an internal planning estimate for travel medical insurance.

        The estimate is intended for trip-budget planning only. It is based on
        trip duration and internal destination risk factors and is not a live
        insurer quotation.

        This tool does not purchase insurance, verify eligibility, provide
        binding coverage terms, or represent an actual insurance policy.

        Args:
            duration_days: Number of travel days.
            destination: Trip destination used for the internal estimate.

        Returns:
            An InsuranceQuoteOutput containing the estimated USD cost,
            coverage disclaimer, provenance, and estimate status.

        Important:
            Actual insurance coverage, exclusions, eligibility, underwriting,
            premium, and provider terms must be verified with a real insurer.
        """
        logging.info(
            "🛡️ Insurance estimate: %s days in %s (env=%s)",
            duration_days,
            destination,
            config.environment,
        )

        if duration_days < 1:
            return InsuranceQuoteOutput(
                status=OperationStatus.FAILED,
                message="Duration must be at least one day.",
                error="duration_days must be >= 1",
            )

        normalized_destination = (
            destination.strip().casefold()
        )

        # Conservative internal planning factors only.
        risk_multiplier = (
            1.2
            if normalized_destination in {"us","usa","united states","uk","united kingdom"}
            else 1.0
        )

        base_rate_usd_per_day = 2.50
        total = (duration_days* base_rate_usd_per_day* risk_multiplier)

        provenance = DataProvenance(
            source="GoWell MY internal planning estimate",
            confidence_score=0.6,
            authority_score=0.4,
            is_mock_data=False,
        )

        return InsuranceQuoteOutput(
            status=OperationStatus.SUCCESS,
            estimate=Money(
                amount=round(total, 2),
                currency="USD",
            ),
            coverage_summary=(
                "Planning estimate only. Actual coverage, "
                "eligibility, exclusions, medical underwriting, "
                "provider terms, and premium must be verified "
                "with a real insurer before purchase."
            ),
            provider_status="ESTIMATE_ONLY",
            provenance=provenance,
            message=(
                f"Estimated insurance cost: "
                f"${total:.2f} USD for {duration_days} day(s)."
            ),
        )

    return get_travel_medical_insurance
