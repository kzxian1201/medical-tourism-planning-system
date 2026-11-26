# ai_service/src/agentic/models/budget.py
from __future__ import annotations
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import Field
from .common import (AgenticBaseModel, Money, MoneyRange, OperationStatus)

class CalculateBudgetInput(AgenticBaseModel):
    """
    Legacy-compatible input.

    The existing CalculateBudgetTool can continue passing
    session_state while the internal budget layer migrates.
    """
    session_state: Dict[str, Any]


class BudgetStatus(str, Enum):
    """Whether the estimate covers the whole trip (E-2, owner decision D-14).

    COMPLETE: every required cost (treatment, outbound and return flight,
    accommodation) is counted, in one currency. INCOMPLETE: at least one is not.
    A summary without a status (older data) must be read as INCOMPLETE.
    """
    COMPLETE = "complete"
    INCOMPLETE = "incomplete"


class BudgetValueClass(str, Enum):
    """Where an amount comes from (E-2, owner decisions D-3 and D-4).

    There is deliberately no "verified" class: no price in GoCare is checked
    against a provider quote yet.
    """
    # Reported by a planning model (its structured output). May count towards an
    # indicative total; never a quote.
    AI_REPORTED_UNVERIFIED = "ai_reported_unverified"
    # A general per-treatment range from the GoCare knowledge base, stated in USD
    # there. Seed data, not a hospital quote.
    SEED_RANGE = "seed_range"
    # Computed by GoCare from a configured rate (local transport per day).
    SYSTEM_ESTIMATE = "system_estimate"
    # No usable amount.
    UNKNOWN = "unknown"
    # An amount was given but is not a valid money value (text, boolean, negative).
    INVALID = "invalid"


class BudgetComponent(AgenticBaseModel):
    category: str
    # The amount in its own currency (midpoint for a range). None when it is
    # unknown, invalid, or its currency was not established: never a placeholder 0.
    estimated_cost: Optional[Money] = None
    source: Optional[str] = None
    notes: Optional[str] = None
    # E-2 additions. None on summaries written before E-2 (not classified).
    value_class: Optional[BudgetValueClass] = None
    # Low/high when the source is a range (treatment cost, seed range).
    cost_range: Optional[MoneyRange] = None
    # The reported number when its currency was not stated. Shown as reported,
    # never counted and never given a currency.
    reported_amount: Optional[float] = None
    currency_established: Optional[bool] = None
    # Whether this amount is part of estimated_total.
    counted_in_total: Optional[bool] = None
    # Whether the trip estimate is incomplete without this component.
    required: Optional[bool] = None
    # Date of the source data where known (seed data).
    source_date: Optional[str] = None


class FinancialSummary(AgenticBaseModel):
    # The currency of estimated_total and of the budget comparison.
    currency: str = "USD"
    components: List[BudgetComponent] = Field(default_factory=list)

    # Sum of the components counted in the total, in `currency`. With
    # budget_status COMPLETE it is the indicative trip total; with INCOMPLETE it
    # is only the known part. None when nothing could be counted (E-2: never a
    # placeholder 0).
    estimated_total: Optional[Money] = None

    budget_range: Optional[MoneyRange] = None
    # True: complete and within budget. False: the known costs alone already
    # exceed it. None: not checked, or not comparable yet (D-14).
    within_budget: Optional[bool] = None
    notes: List[str] = Field(default_factory=list)
    # E-2 additions (None on older summaries: read as incomplete).
    budget_status: Optional[BudgetStatus] = None
    # Required costs that are not in estimated_total, in words.
    missing_components: List[str] = Field(default_factory=list)


class BudgetResult(AgenticBaseModel):
    status: OperationStatus
    financial_summary: FinancialSummary
    message: str
    error: Optional[str] = None
