"""C8 (2026-11-26): the owner-accepted negative-control basis vocabulary and mapping (V4.3 candidate).

Authority:
- A4 (R2.5 ``00_FINAL_OWNER_DECISION_RECORD.md``): classification APPROVED, "classification only":
  NOT_FOUND 2, NOT_CHECKED 4, POLICY_EXCLUSION 2, MIXED 5, LAPSED 1; none CONFIRMED_ABSENT.
- Per-query values: R2.2 ``03_NEGATIVE_CONTROL_FINAL_REVIEW.csv`` column ``r2_2_reviewed_basis``,
  transcribed here verbatim (component lists included). Nothing is newly classified.
- C8 authorised by the owner's final internal execution instruction (2026-11-26, §2).

Engineering decision recorded under C8: A4 left the LAPSED label open between
``EVIDENCE_OF_LAPSE`` and ``INSUFFICIENT_EVIDENCE``. ``EVIDENCE_OF_LAPSE`` is used because it is the
value R2.2 03 already proposed for V3-C01 and it states what was observed (a listing range that ended
before the access date) without implying a finding about current accreditation. It is NOT a
statement that the hospital is unaccredited (R2.2 03 unresolved_issue for V3-C01).

What this module does NOT do:
- it does not change the V4.2 schema, validator or data (``schema.CONTROL_BASIS`` is untouched);
- it does not set ``basis_accepted_by_owner`` (A4 approved a classification, not abstention gold);
- it does not apply the C9 CX-12 override (not authorised);
- it never produces CONFIRMED_ABSENT.
"""
from __future__ import annotations

import copy
from collections import Counter
from typing import Any, Dict, List, Mapping, Sequence, Tuple

from .schema import CONTROL_BASIS as CONTROL_BASIS_V4_2

VOCABULARY_VERSION = "control-basis-v4.3-1.0.0"
NEW_VALUES = ("POLICY_EXCLUSION", "MIXED", "EVIDENCE_OF_LAPSE")
CONTROL_BASIS_V4_3 = CONTROL_BASIS_V4_2 + NEW_VALUES
COMPONENT_VALUES = ("NOT_FOUND_ON_SOURCES_READ", "NOT_CHECKED", "POLICY_EXCLUSION")

# A4 count labels -> V4.3 values (A4 uses short labels).
A4_LABEL = {"NOT_FOUND_ON_SOURCES_READ": "NOT_FOUND", "NOT_CHECKED": "NOT_CHECKED",
            "POLICY_EXCLUSION": "POLICY_EXCLUSION", "MIXED": "MIXED", "EVIDENCE_OF_LAPSE": "LAPSED"}
A4_APPROVED_COUNTS = {"NOT_FOUND": 2, "NOT_CHECKED": 4, "POLICY_EXCLUSION": 2, "MIXED": 5, "LAPSED": 1}

SOURCE_REF = "r2.2-consolidated-owner-acceptance-20261126/03_NEGATIVE_CONTROL_FINAL_REVIEW.csv#r2_2_reviewed_basis"

# query_id -> (basis, components, qualifiers). Qualifiers are R2.2 03 annotations kept verbatim in meaning.
MAPPING: Dict[str, Tuple[str, Tuple[str, ...], Tuple[str, ...]]] = {
    "V3-A03": ("NOT_FOUND_ON_SOURCES_READ", (), ()),
    "V3-A04": ("MIXED", ("NOT_CHECKED", "NOT_FOUND_ON_SOURCES_READ"),
               ("NOT_FOUND component rests on INC-01 reads; effective clean basis NOT_CHECKED",)),
    "V3-C01": ("EVIDENCE_OF_LAPSE", (), ("lapsed listing range is not proof of non-accreditation now",)),
    "V3-D01": ("POLICY_EXCLUSION", (), ()),
    "V3-D02": ("POLICY_EXCLUSION", (), ()),
    "V3-H05": ("NOT_CHECKED", (), ()),
    "V3-L03": ("MIXED", ("NOT_FOUND_ON_SOURCES_READ", "NOT_CHECKED"), ()),
    "V3-P01": ("NOT_CHECKED", (), ()),
    "V3-R03": ("MIXED", ("NOT_FOUND_ON_SOURCES_READ", "POLICY_EXCLUSION"), ("no fitness-to-travel claims",)),
    "V3-R04": ("MIXED", ("POLICY_EXCLUSION", "NOT_CHECKED"), ("strict Q6: no knee->hip reuse; no hip source read",)),
    "V3-V02": ("MIXED", ("NOT_FOUND_ON_SOURCES_READ", "NOT_CHECKED"), ()),
    "V3-V03": ("NOT_FOUND_ON_SOURCES_READ", (), ()),
    "V3-V04": ("NOT_CHECKED", (), ()),
    "V3-V05": ("NOT_CHECKED", (), ("CX-12 finding label overstates what was checked (C9 not applied)",)),
}


class ControlBasisError(ValueError):
    pass


def mapping_counts() -> Dict[str, int]:
    return dict(Counter(A4_LABEL[basis] for basis, _, _ in MAPPING.values()))


def check_mapping() -> None:
    """The persisted mapping must reproduce the A4 approved counts and use only allowed values."""
    for qid, (basis, components, _) in MAPPING.items():
        if basis not in CONTROL_BASIS_V4_3 or basis in ("CONFIRMED_ABSENT", "NOT_RECORDED"):
            raise ControlBasisError(f"{qid}: basis not allowed")
        if (basis == "MIXED") != bool(components):
            raise ControlBasisError(f"{qid}: MIXED needs >= 2 components; other values take none")
        if basis == "MIXED" and (len(set(components)) < 2 or any(c not in COMPONENT_VALUES for c in components)):
            raise ControlBasisError(f"{qid}: invalid MIXED components")
    if mapping_counts() != A4_APPROVED_COUNTS:
        raise ControlBasisError("mapping counts differ from the A4 approved counts")


def apply_to_queries(queries: Sequence[Mapping[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Return (V4.3 candidate queries, change log). The input is never modified.

    Only queries whose V4.2 basis is NOT_RECORDED and that A4 classified are changed. Every mapped query
    must exist, be a control, and still be NOT_RECORDED; anything else is an error (no silent skip).
    """
    check_mapping()
    out = [copy.deepcopy(dict(q)) for q in queries]
    by_id = {q["query_id"]: q for q in out}
    if len(by_id) != len(out):
        raise ControlBasisError("duplicate query_id")
    missing = sorted(set(MAPPING) - set(by_id))
    if missing:
        raise ControlBasisError(f"mapped queries missing from the input: {missing}")
    unmapped = sorted(q["query_id"] for q in out if q.get("negative_control_basis") == "NOT_RECORDED"
                      and q["query_id"] not in MAPPING)
    if unmapped:
        raise ControlBasisError(f"NOT_RECORDED controls with no accepted classification: {unmapped}")
    log = []
    for qid, (basis, components, qualifiers) in sorted(MAPPING.items()):
        q = by_id[qid]
        if q.get("control_type") in (None, "NONE"):
            raise ControlBasisError(f"{qid}: not a negative control")
        if q.get("negative_control_basis") != "NOT_RECORDED":
            raise ControlBasisError(f"{qid}: expected NOT_RECORDED, found another basis")
        q["negative_control_basis"] = basis
        q["negative_control_basis_components"] = list(components)
        q["negative_control_basis_qualifiers"] = list(qualifiers)
        q["negative_control_basis_provenance"] = {"vocabulary": VOCABULARY_VERSION, "source": SOURCE_REF,
                                                   "authority": "A4 (R2.5 00), classification only"}
        # A4 approved a classification only: not abstention gold, not owner-accepted basis, not CONFIRMED_ABSENT.
        log.append({"query_id": qid, "field": "negative_control_basis", "before": "NOT_RECORDED", "after": basis,
                    "components": list(components)})
    return out, log


def validate_v4_3_controls(queries: Sequence[Mapping[str, Any]]) -> List[str]:
    """Errors for a V4.3 candidate's control bases (empty list = valid)."""
    errors = []
    for q in queries:
        basis = q.get("negative_control_basis")
        is_control = q.get("control_type") not in (None, "NONE")
        if not is_control:
            if basis is not None:
                errors.append(f"{q.get('query_id')}: basis on a non-control")
            continue
        if basis not in CONTROL_BASIS_V4_3:
            errors.append(f"{q.get('query_id')}: unknown basis")
        if basis == "NOT_RECORDED":
            errors.append(f"{q.get('query_id')}: still NOT_RECORDED in V4.3")
        if basis == "CONFIRMED_ABSENT":
            errors.append(f"{q.get('query_id')}: CONFIRMED_ABSENT is not supported by any accepted evidence")
        comps = q.get("negative_control_basis_components", [])
        if basis == "MIXED" and len(set(comps)) < 2:
            errors.append(f"{q.get('query_id')}: MIXED without >= 2 components")
        if q.get("basis_accepted_by_owner") is True and basis in ("NOT_FOUND_ON_SOURCES_READ", "NOT_CHECKED",
                                                                  "MIXED", "EVIDENCE_OF_LAPSE"):
            errors.append(f"{q.get('query_id')}: owner-accepted gold basis not allowed for this value")
    return errors
