# ai_service/src/agentic/policies/travel.py
from __future__ import annotations
from datetime import date
from typing import Any, Optional
from ..models.verification import PolicySeverity, PolicyViolation
from .base import BasePolicy, PolicyContext, PolicyResult

def _normalize(value: Any) -> str:
    if value is None:
        return ""

    return " ".join(
        str(value).strip().casefold().split()
    )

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

class TravelPolicy(BasePolicy):
    """
    Travel timing and route validation.

    Responsibility: WHEN and HOW travel occurs.

    DestinationPolicy owns geographic destination consistency.
    RecoveryPolicy owns medical recovery timing.
    """
    name = "travel_policy"

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        requirements = context.state.get("requirements")

        if requirements is None:
            return PolicyResult(
                violations=[
                    PolicyViolation(
                        policy=self.name,
                        rule="requirements_available",
                        severity=PolicySeverity.ERROR,
                        message=("Travel requirements are missing."),
                        field="requirements",
                    )
                ]
            )

        violations = []

        origin = _normalize(requirements.origin_city)
        destination = _normalize(requirements.destination_city)

        if (origin and destination and origin == destination):
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="origin_destination_different",
                    severity=PolicySeverity.ERROR,
                    message=(
                        "Origin and destination "
                        "cannot be identical."
                    ),
                    field="destination_city",
                )
            )

        departure_date = _parse_date(requirements.departure_date)
        return_date = _parse_date(requirements.return_date)

        if (requirements.departure_date and departure_date is None):
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="departure_date_valid",
                    severity=PolicySeverity.ERROR,
                    message=(
                        "Departure date must be a valid "
                        "calendar date in YYYY-MM-DD format."
                    ),
                    field="departure_date",
                )
            )

        if (requirements.return_date and return_date is None):
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="return_date_valid",
                    severity=PolicySeverity.ERROR,
                    message=(
                        "Return date must be a valid "
                        "calendar date in YYYY-MM-DD format."
                    ),
                    field="return_date",
                )
            )

        if (departure_date is not None and return_date is not None and return_date < departure_date):
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="travel_date_order",
                    severity=PolicySeverity.ERROR,
                    message=(
                        "Return date cannot be earlier "
                        "than departure date."
                    ),
                    field="return_date",
                )
            )

        flight = context.state.get("final_selected_flight")

        if flight is not None and not getattr(flight, "segments", []):
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="flight_segments_present",
                    severity=PolicySeverity.ERROR,
                    message=(
                        "A selected flight must contain "
                        "at least one flight segment."
                    ),
                    field="segments",
                )
            )

        return PolicyResult(violations=violations)
