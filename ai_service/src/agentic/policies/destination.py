# ai_service/src/agentic/policies/destination.py
from __future__ import annotations
from typing import Any
from ..models.verification import PolicySeverity, PolicyViolation
from .base import BasePolicy, PolicyContext, PolicyResult

def _normalize(value: Any) -> str:
    if value is None:
        return ""

    return " ".join(
        str(value).strip().casefold().split()
    )

class DestinationPolicy(BasePolicy):
    """
    Validates destination consistency.

    Responsibility:
        WHERE the medical tourism plan takes place.

    Does not evaluate:
        - flight dates
        - flight duration
        - recovery timing
        - budget
    """
    name = "destination_policy"

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        state = context.state
        requirements = state.get("requirements")

        if requirements is None:
            return PolicyResult(
                violations=[
                    PolicyViolation(
                        policy=self.name,
                        rule="requirements_available",
                        severity=PolicySeverity.ERROR,
                        message=(
                            "Destination cannot be "
                            "validated because planning "
                            "requirements are missing."
                        ),
                        field="requirements",
                    )
                ]
            )

        violations = []

        destination_country = _normalize(requirements.destination_country)

        if not destination_country:
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="destination_country_required",
                    severity=PolicySeverity.ERROR,
                    message=("Destination country is required."),
                    field="destination_country",
                )
            )
            return PolicyResult(violations=violations)

        destination_city = _normalize(requirements.destination_city)

        medical_plan = state.get("final_selected_medical_plan")

        if medical_plan is not None:
            clinic_location = _normalize(medical_plan.clinic_location)

            if (destination_city and clinic_location and destination_city not in clinic_location and clinic_location not in destination_city):
                violations.append(
                    PolicyViolation(
                        policy=self.name,
                        rule="medical_destination_city_match",
                        severity=PolicySeverity.ERROR,
                        message=(
                            "The selected medical facility "
                            "does not match the requested "
                            "destination city."
                        ),
                        field="clinic_location",
                    )
                )

        accommodation = state.get("final_selected_accommodation")

        if accommodation is not None:
            accommodation_country = _normalize(accommodation.country)

            if (accommodation_country and accommodation_country != destination_country):
                violations.append(
                    PolicyViolation(
                        policy=self.name,
                        rule="accommodation_country_match",
                        severity=PolicySeverity.ERROR,
                        message=(
                            "Selected accommodation country "
                            "does not match the planning "
                            "destination country."
                        ),
                        field="country",
                    )
                )

            accommodation_city = _normalize(accommodation.city)

            if (destination_city and accommodation_city and accommodation_city != destination_city):
                violations.append(
                    PolicyViolation(
                        policy=self.name,
                        rule="accommodation_city_match",
                        severity=PolicySeverity.ERROR,
                        message=(
                            "Selected accommodation city "
                            "does not match the requested "
                            "destination city."
                        ),
                        field="city",
                    )
                )

        return PolicyResult(violations=violations)
