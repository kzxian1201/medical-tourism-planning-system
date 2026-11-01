# ai_service/src/agentic/policies/data_integrity.py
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

class DataIntegrityPolicy(BasePolicy):
    """
    Validates basic structural and semantic consistency of
    state data.

    This policy does NOT decide whether a plan is medically
    appropriate.

    It checks whether the data itself is internally valid.
    """

    name = "data_integrity_policy"

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        state = context.state
        violations = []

        requirements = state.get("requirements")

        if requirements is not None:
            violations.extend(self._validate_requirements(requirements))

        medical_plan = state.get("final_selected_medical_plan")

        if medical_plan is not None:
            violations.extend(self._validate_medical_plan(medical_plan))

        flight = state.get("final_selected_flight")

        if flight is not None:
            violations.extend(self._validate_flight(flight))

        accommodation = state.get("final_selected_accommodation")

        if accommodation is not None:
            violations.extend(self._validate_accommodation(accommodation))

        evidence = state.get("evidence")

        if evidence is not None:
            violations.extend(self._validate_evidence(evidence))

        return PolicyResult(violations=violations)

    def _validate_requirements(self, requirements: Any) -> list[PolicyViolation]:
        violations = []

        if requirements.num_guests < 1:
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="num_guests_positive",
                    severity=PolicySeverity.CRITICAL,
                    message=(
                        "Number of guests must be "
                        "at least one."
                    ),
                    field="num_guests",
                )
            )

        departure = _parse_date(requirements.departure_date)
        return_date = _parse_date(requirements.return_date)

        if (requirements.departure_date and departure is None):
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="departure_date_valid",
                    severity=PolicySeverity.CRITICAL,
                    message=("Departure date is invalid."),
                    field="departure_date",
                )
            )

        if (requirements.return_date and return_date is None):
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="return_date_valid",
                    severity=PolicySeverity.CRITICAL,
                    message=("Return date is invalid."),
                    field="return_date",
                )
            )

        if (departure is not None and return_date is not None and return_date < departure):
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="date_range_valid",
                    severity=PolicySeverity.CRITICAL,
                    message=(
                        "Return date cannot be earlier "
                        "than departure date."
                    ),
                    field="return_date",
                )
            )

        return violations

    def _validate_medical_plan(self, plan: Any) -> list[PolicyViolation]:
        violations = []

        recovery_days = getattr(plan,"required_recovery_days", None)

        if (recovery_days is not None and recovery_days < 0):
            violations.append(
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
            )

        estimated_cost = getattr(plan, "estimated_cost", None)

        if estimated_cost is not None:
            if estimated_cost.min < 0:
                violations.append(
                    PolicyViolation(
                        policy=self.name,
                        rule="medical_cost_non_negative",
                        severity=PolicySeverity.CRITICAL,
                        message=("Medical cost cannot be negative."),
                        field="estimated_cost",
                    )
                )

            if (estimated_cost.max < estimated_cost.min):
                violations.append(
                    PolicyViolation(
                        policy=self.name,
                        rule="medical_cost_range_valid",
                        severity=PolicySeverity.CRITICAL,
                        message=(
                            "Medical cost minimum cannot "
                            "exceed the maximum."
                        ),
                        field="estimated_cost",
                    )
                )

        return violations

    def _validate_flight(self, flight: Any) -> list[PolicyViolation]:
        violations = []

        segments = getattr(flight, "segments", [])

        if not segments:
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="flight_segments_required",
                    severity=PolicySeverity.CRITICAL,
                    message=(
                        "A flight must contain at least "
                        "one segment."
                    ),
                    field="segments",
                )
            )
            return violations

        for index, segment in enumerate(segments):
            if segment.number_of_stops < 0:
                violations.append(
                    PolicyViolation(
                        policy=self.name,
                        rule="flight_stops_non_negative",
                        severity=PolicySeverity.CRITICAL,
                        message=(
                            f"Flight segment {index} "
                            "contains a negative stop count."
                        ),
                        field="segments",
                    )
                )

        total_cost = getattr(flight, "total_cost", None)

        if total_cost is not None and total_cost.amount < 0:
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="flight_cost_non_negative",
                    severity=PolicySeverity.CRITICAL,
                    message=("Flight cost cannot be negative."),
                    field="total_cost",
                )
            )

        return violations

    def _validate_accommodation(self, accommodation: Any) -> list[PolicyViolation]:
        violations = []

        cost = getattr(accommodation,"cost_per_night",None)

        if cost is not None and cost.amount < 0:
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="accommodation_cost_non_negative",
                    severity=PolicySeverity.CRITICAL,
                    message=(
                        "Accommodation cost cannot "
                        "be negative."
                    ),
                    field="cost_per_night",
                )
            )

        total = getattr(accommodation, "total_cost_estimate",None)

        if total is not None and total.amount < 0:
            violations.append(
                PolicyViolation(
                    policy=self.name,
                    rule="accommodation_total_non_negative",
                    severity=PolicySeverity.CRITICAL,
                    message=(
                        "Accommodation total cost cannot "
                        "be negative."
                    ),
                    field="total_cost_estimate",
                )
            )

        return violations

    def _validate_evidence(self, evidence_collection: Any) -> list[PolicyViolation]:
        violations = []

        seen_ids = set()

        for item in evidence_collection.items:
            if item.evidence_id in seen_ids:
                violations.append(
                    PolicyViolation(
                        policy=self.name,
                        rule="evidence_id_unique",
                        severity=PolicySeverity.ERROR,
                        message=(
                            f"Duplicate evidence ID "
                            f"'{item.evidence_id}' detected."
                        ),
                        field="evidence_id",
                    )
                )

            seen_ids.add(item.evidence_id)

            if not item.title.strip():
                violations.append(
                    PolicyViolation(
                        policy=self.name,
                        rule="evidence_title_required",
                        severity=PolicySeverity.ERROR,
                        message=("Evidence title cannot be empty."),
                        field="title",
                    )
                )

        return violations