# ai_service/src/agentic/demo/scenario.py
"""The one synthetic demo scenario (E-5.0), shared by demo mode, E-5A and E-5B.

Jakarta -> Kuala Lumpur, knee replacement, wheelchair access, USD.

Everything here is invented for the demo and says so:
- every facility, treatment, airline, hotel and service name is fictional and
  carries "(synthetic)" in its name; no real hospital, supplier or price is used;
- every option carries provenance.is_mock_data = True, so E-4 labels the medical
  details "Synthetic demo data" and the flight disclaimer marks fares estimated;
- no option claims a booking, a confirmation or availability.

The planner outputs are JSON text, exactly what a model returns, and are
parsed by the scripted agents with langchain's own structured-output parser.

Trip dates, the treatment date included, are user input: they live in the
demo traveller's profile (DEMO_PROFILE), are entered explicitly, and are never
derived from anything else. The scripted planners never read or set dates.
"""
from __future__ import annotations

import copy
import json
from typing import Any, Dict

SCENARIO_ID = "gocare-demo-jakarta-kl-knee-v1"
SYNTHETIC_SOURCE = "GoWell MY synthetic demo scenario (fictional; not a real hospital, supplier or price)"
# A fixed provenance time keeps every run of the scenario identical.
SCENARIO_TIMESTAMP = "2026-11-16T00:00:00Z"
NOT_BOOKED = "Suggestion only · not booked."

# ---------------------------------------------------------------------------
# The demo traveller (user input, as the profile page sends it)
# ---------------------------------------------------------------------------

DEMO_REQUEST = "I need a knee replacement in Kuala Lumpur. I use a wheelchair."

# Explicit trip dates. Recovery (Strict A): available = return - treatment =
# 2026-12-22 - 2026-12-03 = 19 days.
DEPARTURE_DATE = "2026-12-01"
TREATMENT_DATE = "2026-12-03"
RETURN_DATE = "2026-12-22"

DEMO_PROFILE: Dict[str, Any] = {
    "name": "Demo Traveller (synthetic)",
    "originCity": "Jakarta",
    "destinationCountry": "Malaysia",
    "medicalDestinationCity": "Kuala Lumpur",
    "medicalPurpose": "Knee replacement",
    "departureDate": DEPARTURE_DATE,
    "treatmentDate": TREATMENT_DATE,
    "returnDate": RETURN_DATE,
    "estimatedBudget": {"amount": 15000, "currency": "USD"},
    "accessibilityNeeds": ["Wheelchair access"],
}


def demo_profile(**changes: Any) -> Dict[str, Any]:
    """A copy of DEMO_PROFILE; a change whose value is None removes that key."""
    profile = copy.deepcopy(DEMO_PROFILE)
    for key, value in changes.items():
        if value is None:
            profile.pop(key, None)
        else:
            profile[key] = value
    return profile


# ---------------------------------------------------------------------------
# Scripted planner outputs (JSON-compatible; parsed like model output)
# ---------------------------------------------------------------------------

def _provenance() -> Dict[str, Any]:
    return {"source": SYNTHETIC_SOURCE, "timestamp": SCENARIO_TIMESTAMP, "is_mock_data": True,
            "confidence_score": 0.0, "authority_score": 0.0}


# Plan 1 fits the trip (14 <= 19 days: PASS). Plan 2 needs 21 days, more than
# the trip allows (BLOCK), and has no price (unknown, never 0).
MEDICAL_OUTPUT: Dict[str, Any] = {
    "medical_plan_options": [
        {
            "id": "demo-med-1",
            "treatment_name": "Knee Replacement (synthetic demo)",
            "clinic_name": "Demo Orthopaedic Centre (synthetic)",
            "clinic_location": "Kuala Lumpur, Malaysia",
            "estimated_cost": {"min": 9000, "max": 11000, "currency": "USD"},
            "required_recovery_days": 14,
            "brief_description": ("Synthetic demo option. The facility is fictional; the price and "
                                  "recovery time are invented for the demo."),
            "provenance": _provenance(),
        },
        {
            "id": "demo-med-2",
            "treatment_name": "Knee Replacement (synthetic demo)",
            "clinic_name": "Demo Joint Care Clinic (synthetic)",
            "clinic_location": "Kuala Lumpur, Malaysia",
            "estimated_cost": None,
            "required_recovery_days": 21,
            "brief_description": ("Synthetic demo option with no price. The facility is fictional; "
                                  "the recovery time is invented for the demo."),
            "provenance": _provenance(),
        },
    ],
}

# Outbound flight only: the return flight is never priced (E-2, L-1).
TRAVEL_OUTPUT: Dict[str, Any] = {
    "medical_destination_city": "Kuala Lumpur",
    "flight_suggestions": [
        {
            "id": "demo-fl-1",
            "total_cost": {"amount": 220, "currency": "USD"},
            "duration": "3h",
            "airline_names": "Demo Air (synthetic)",
            "segments": [{"departure_iata": "CGK", "arrival_iata": "KUL",
                          "departure_time": f"{DEPARTURE_DATE}T08:00", "arrival_time": f"{DEPARTURE_DATE}T11:00",
                          "duration": "3h", "carrier_code": "ZZ", "number": "101"}],
            "notes": "Synthetic demo flight. Not a real fare, schedule or booking.",
            "provenance": _provenance(),
        },
        {
            "id": "demo-fl-2",
            "total_cost": None,
            "duration": "5h",
            "airline_names": "Demo Connect (synthetic)",
            "segments": [{"departure_iata": "CGK", "arrival_iata": "KUL",
                          "departure_time": f"{DEPARTURE_DATE}T13:00", "arrival_time": f"{DEPARTURE_DATE}T18:00",
                          "duration": "5h", "carrier_code": "ZZ", "number": "205"}],
            "notes": "Synthetic demo flight with no fare. Not a real schedule or booking.",
            "provenance": _provenance(),
        },
    ],
    "accommodation_suggestions": [
        {
            "id": "demo-htl-1",
            "name": "Demo Accessible Residence (synthetic)",
            "location": "Near the demo clinic",
            "country": "Malaysia",
            "city": "Kuala Lumpur",
            "cost_per_night": {"amount": 70, "currency": "USD"},
            "accessibility_features": ["Wheelchair-accessible room (synthetic demo data)"],
            "availability": "Unknown",
            "notes": "Synthetic demo hotel. Not a real property, rate or reservation.",
            "provenance": _provenance(),
        },
        {
            "id": "demo-htl-2",
            "name": "Demo Garden Suites (synthetic)",
            "location": "Kuala Lumpur city centre",
            "country": "Malaysia",
            "city": "Kuala Lumpur",
            "cost_per_night": None,
            "accessibility_features": ["Step-free entrance (synthetic demo data)"],
            "availability": "Unknown",
            "notes": "Synthetic demo hotel with no rate. Not a real property or reservation.",
            "provenance": _provenance(),
        },
    ],
    "message": "Synthetic demo travel options.",
}

LOGISTICS_OUTPUT: Dict[str, Any] = {
    "local_transport_suggestions": [
        {
            "id": "demo-tr-1",
            "service_name": "Demo wheelchair-accessible taxi (synthetic)",
            "type": "taxi",
            "provider": "Synthetic demo provider",
            "estimated_cost_per_transfer": None,
            "country": "Malaysia",
            "city": "Kuala Lumpur",
            "accessibility_features": ["Wheelchair ramp (synthetic demo data)"],
            "notes": NOT_BOOKED,
            "provenance": _provenance(),
        },
    ],
    "additional_local_services_suggestions": [
        {"id": "demo-svc-1", "name": "Demo wheelchair rental (synthetic)", "notes": NOT_BOOKED,
         "is_mock_data": True},
    ],
    "dietary_recommendations": [
        {"id": "demo-diet-1", "name": "Demo food court near the clinic (synthetic)", "notes": NOT_BOOKED,
         "is_mock_data": True},
    ],
    "message": "Synthetic demo logistics suggestions.",
}

VERIFIER_OUTPUT: Dict[str, Any] = {
    "verdict": {
        "decision": "pass",
        "feedback": ("Scripted demo verifier: synthetic data checked against the demo scenario only; "
                     "not an independent verification."),
    },
    "message": "Scripted demo verifier.",
}


def output_text(output: Dict[str, Any]) -> str:
    """The planner output as the JSON text a model would return."""
    return json.dumps(output, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Synthetic recovery evidence (strict Q6, P7-RM-23)
# ---------------------------------------------------------------------------

def demo_recovery_registry():
    """The demo's recovery evidence: SYNTHETIC, for the fictional demo plans only.

    It lets the demo show the whole workflow (PASS for plan 1, BLOCK for plan 2).
    Every check that uses it is flagged evidence_synthetic and says it is not a
    medical source. Live mode never uses it: there the registry comes from the
    reviewed file, which has no approved entry, so recovery is INCOMPLETE.
    """
    from ai_service.src.agentic.models.recovery_evidence import (
        EvidenceStatus, RecoveryEvidence, RecoveryEvidenceRegistry,
    )

    def entry(plan_id: str, days: int) -> RecoveryEvidence:
        return RecoveryEvidence(
            evidence_id=f"DEMO-SYNTHETIC-{plan_id}", synthetic_plan_id=plan_id, min_recovery_days=days,
            source_title="Synthetic demo value (fictional; not a medical source)",
            source_citation=SYNTHETIC_SOURCE, reviewed_by="demo scenario", reviewed_on=SCENARIO_TIMESTAMP[:10],
            status=EvidenceStatus.APPROVED)

    return RecoveryEvidenceRegistry([entry("demo-med-1", 14), entry("demo-med-2", 21)],
                                    origin="demo scenario (synthetic)", synthetic=True)
