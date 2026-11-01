# ai_service/src/agentic/policies/recovery.py
from __future__ import annotations
from datetime import date
from typing import Any, Optional
from ..models.verification import PolicySeverity, PolicyViolation
from .base import BasePolicy, PolicyContext, PolicyResult

def _parse_date(value: Optional[Any]) -> Optional[date]:
    if value is None:
        return None

    if isinstance(value, date):
        return value

    if not isinstance(value, str):
        return None

    try:
        return date.fromisoformat(value)
    except ValueError:
        return None

class RecoveryPolicy(BasePolicy):
    """
    Validates timing around post-treatment recovery.

    The medical plan supplies the required recovery duration
    and, when available, the treatment date.

    This policy does not invent medical recovery durations
    or treatment dates.

    RecoveryPolicy owns:
        - recovery duration validity
        - treatment-to-travel recovery timing

    TravelPolicy owns:
        - basic travel date validity

    DataIntegrityPolicy owns:
        - structural date consistency.
    """
    name = "recovery_policy"

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        state = context.state
        medical_plan = state.get("final_selected_medical_plan")

        if medical_plan is None:
            return PolicyResult()

        recovery_days = getattr(medical_plan, "required_recovery_days", None)

        if recovery_days is None:
            return PolicyResult(
                violations=[
                    PolicyViolation(
                        policy=self.name,
                        rule="recovery_duration_available",
                        severity=PolicySeverity.ERROR,
                        message=(
                            "Required medical recovery "
                            "duration is unavailable."
                        ),
                        field="required_recovery_days",
                    )
                ]
            )

        if recovery_days < 0:
            return PolicyResult(
                violations=[
                    PolicyViolation(
                        policy=self.name,
                        rule="recovery_days_non_negative",
                        severity=PolicySeverity.CRITICAL,
                        message=(
                            "Recovery duration cannot "
                            "be negative."
                        ),
                        field="required_recovery_days",
                    )
                ]
            )

        requirements = state.get("requirements")

        if requirements is None:
            return PolicyResult()

        departure_date = _parse_date(getattr(requirements, "departure_date", None))

        if departure_date is None:
            return PolicyResult()

        return_date = _parse_date(getattr(requirements, "return_date", None))

        if (return_date is not None and return_date < departure_date):
            return PolicyResult(
                violations=[
                    PolicyViolation(
                        policy=self.name,
                        rule="travel_date_order",
                        severity=PolicySeverity.CRITICAL,
                        message=(
                            "Return date cannot be earlier "
                            "than departure date."
                        ),
                        field="return_date",
                    )
                ]
            )

        treatment_date = self._extract_treatment_date(medical_plan)

        if treatment_date is None:
            return PolicyResult(
                violations=[
                    PolicyViolation(
                        policy=self.name,
                        rule="treatment_date_available",
                        severity=PolicySeverity.WARNING,
                        message=(
                            "Treatment date is unavailable, "
                            "so the required post-treatment "
                            "recovery period could not be "
                            "fully verified."
                        ),
                        field="treatment_date",
                    )
                ]
            )

        recovery_end_date = treatment_date + __import__("datetime").timedelta(days=recovery_days)

        if departure_date < recovery_end_date:
            return PolicyResult(
                violations=[
                    PolicyViolation(
                        policy=self.name,
                        rule="minimum_recovery_period",
                        severity=PolicySeverity.CRITICAL,
                        message=(
                            "The planned departure date "
                            "does not provide the required "
                            "post-treatment recovery period."
                        ),
                        field="departure_date",
                    )
                ]
            )

        return PolicyResult()

    @staticmethod
    def _extract_treatment_date(medical_plan: Any) -> Optional[date]:
        """
        Extract an explicitly supplied treatment date.

        No treatment date is inferred from travel dates.
        """
        value = getattr(medical_plan, "treatment_date",None)

        return _parse_date(value)