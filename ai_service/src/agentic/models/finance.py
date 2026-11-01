# ai_service/src/agentic/models/finance.py
from pydantic import Field, field_validator
from .common import AgenticBaseModel

class CurrencyConverterInput(AgenticBaseModel):
    """
    Input contract for currency conversion.
    """
    amount: float = Field(..., description="Amount of money to convert.")
    base_currency: str = Field(..., description="Base currency code.")
    target_currency: str = Field(..., description="Target currency code.")

    @field_validator(
        "base_currency",
        "target_currency",
    )
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.strip().upper()