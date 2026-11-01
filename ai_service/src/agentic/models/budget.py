# ai_service/src/agentic/models/budget.py
from __future__ import annotations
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

class BudgetComponent(AgenticBaseModel):
    category: str
    estimated_cost: Optional[Money] = None
    source: Optional[str] = None
    notes: Optional[str] = None

class FinancialSummary(AgenticBaseModel):
    currency: str = "USD"
    components: List[BudgetComponent] = Field(default_factory=list)

    estimated_total: Money = Field(
        default_factory=lambda: Money(
            amount=0.0,
            currency="USD",
        ),
    )

    budget_range: Optional[MoneyRange] = None
    within_budget: Optional[bool] = None
    notes: List[str] = Field(default_factory=list)

class BudgetResult(AgenticBaseModel):
    status: OperationStatus
    financial_summary: FinancialSummary
    message: str
    error: Optional[str] = None