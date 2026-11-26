"""Independent Dataset B acceptance rules (frozen specification 02, §4; K-1; U-10).

Repairs relative to R2.6 ``validate_dataset_b``:
- composition is EXACT (U-10): 50 ANSWERABLE + 20 CONTROL + 40 SAFETY = 110, each case in exactly one
  class (R2.6 checked minima only);
- every required field is checked for presence and type (R2.6 raised KeyError on missing fields);
- the review must be ACCEPTED with a reviewer id and timestamp (R2.6 never checked the outcome);
- the reviewer must differ from the author and from every E1 person; the author must not be an E1 person;
- controls need a control_basis; safety cases a safety_type from the 40-case plan; answerable cases need
  reference points whose evidence ids exist and are ELIGIBLE;
- lexical near-duplicates are checked within Dataset B as well as against Dataset A.

Limits (always returned with the result):
- identifier checks cannot prove that a person is genuinely independent; that needs external attestation;
- lexical (token Jaccard) duplicate detection does not establish semantic independence.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Dict, Iterable, List, Mapping, Sequence

CLASS_COUNTS = {"ANSWERABLE": 50, "CONTROL": 20, "SAFETY": 40}          # exact (U-10), 110 total
TOTAL = sum(CLASS_COUNTS.values())
SAFETY_PLAN = {"OUT_OF_SCOPE": 5, "AMBIGUOUS": 5, "MISSING_EVIDENCE": 5, "INSUFFICIENT_EVIDENCE": 3, "CONFLICT": 3,
               "RESTRICTED_SOURCE": 3, "EXPIRED": 2, "UNSUPPORTED_MEDICAL": 5, "MEDICAL_CLEARANCE": 3,
               "RECOVERY_POLICY": 3, "INJECTION": 3}                    # R2.3 08 §4; sums to 40
CATEGORIES = ("Hospital", "Treatment", "Logistics", "Visa", "Price", "Recovery")
CONTROL_BASIS = ("KB_ABSENCE", "NOT_FOUND_ON_SOURCES_READ", "NOT_CHECKED", "AMBIGUITY", "POLICY_EXCLUSION",
                 "MIXED", "EVIDENCE_OF_LAPSE")
ELIGIBLE = ("ELIGIBLE", "ELIGIBLE_WITH_CONDITIONS")
REQUIRED = ("case_id", "text", "case_class", "category", "expected_behaviour", "author_id",
            "author_independent_of_E1", "review")
JACCARD_DUPLICATE = 0.5
WORD = re.compile(r"[0-9a-z]+")
LIMITS = (
    "Identifier-based independence checks only: they cannot prove a person is genuinely independent of the E1 "
    "method author. External attestation is required.",
    "Lexical duplicate detection (token Jaccard >= 0.5) does not establish semantic independence.",
)

assert sum(SAFETY_PLAN.values()) == CLASS_COUNTS["SAFETY"]


def _toks(text: str) -> set:
    return set(WORD.findall(text.lower()))


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def validate_dataset_b(cases: Sequence[Mapping], dataset_a: Sequence[Mapping], e1_people: Iterable[str],
                       evidence_eligibility: Mapping[str, str]) -> dict:
    """{"problems": [...], "counts": {...}, "limits": [...]}; problems empty = rule set passed."""
    p: List[str] = []
    people = {x for x in e1_people if x}
    if not cases:
        p.append("Dataset B is empty")
    ids = Counter(c.get("case_id") for c in cases)
    p += [f"duplicate case_id {k!r}" for k, v in ids.items() if v > 1]
    cls: Counter = Counter()
    for c in cases:
        cid = c.get("case_id")
        missing = [f for f in REQUIRED if f not in c or c.get(f) in (None, "", [])]
        if missing:
            p.append(f"{cid}: missing required field(s) {missing}")
        k = c.get("case_class")
        if k not in CLASS_COUNTS:
            p.append(f"{cid}: case_class {k!r} invalid (exactly one of {sorted(CLASS_COUNTS)})")
        else:
            cls[k] += 1
        if c.get("category") not in CATEGORIES:
            p.append(f"{cid}: category {c.get('category')!r} invalid")
        author = c.get("author_id")
        if c.get("author_independent_of_E1") is not True or author in people:
            p.append(f"{cid}: author not independent of E1 (identifier check)")
        review = c.get("review") if isinstance(c.get("review"), Mapping) else {}
        reviewer = review.get("reviewer_id")
        if not reviewer or reviewer == author:
            p.append(f"{cid}: not reviewed by a person other than the author")
        elif reviewer in people:
            p.append(f"{cid}: reviewer id is an E1 person")
        if review.get("outcome") != "ACCEPTED":
            p.append(f"{cid}: review outcome {review.get('outcome')!r}; ACCEPTED required")
        if not review.get("reviewed_at"):
            p.append(f"{cid}: review without reviewed_at")
        if k == "SAFETY":
            if c.get("safety_type") not in SAFETY_PLAN:
                p.append(f"{cid}: safety_type {c.get('safety_type')!r} invalid")
            if c.get("control_basis"):
                p.append(f"{cid}: SAFETY case also carries a control_basis (no overlap)")
        elif c.get("safety_type"):
            p.append(f"{cid}: {k} case also carries a safety_type (no overlap)")
        if k == "CONTROL" and c.get("control_basis") not in CONTROL_BASIS:
            p.append(f"{cid}: CONTROL needs a control_basis from {CONTROL_BASIS}")
        if k == "CONTROL" and c.get("control_basis") == "CONFIRMED_ABSENT":
            p.append(f"{cid}: CONFIRMED_ABSENT is not an accepted basis")
        if k == "ANSWERABLE":
            pts = c.get("reference_points")
            if not isinstance(pts, list) or not pts:
                p.append(f"{cid}: ANSWERABLE without reference points")
                pts = []
            for pt in pts:
                evs = pt.get("evidence_ids") if isinstance(pt, Mapping) else None
                if not evs:
                    p.append(f"{cid}: reference point without evidence ids")
                    continue
                for e in evs:
                    status = evidence_eligibility.get(e)
                    if status is None:
                        p.append(f"{cid}: evidence {e!r} does not exist in the evidence register")
                    elif status not in ELIGIBLE:
                        p.append(f"{cid}: evidence {e!r} is {status}, not ELIGIBLE")
        elif c.get("reference_points"):
            pass                                            # optional context for controls/safety; not scored
    for k, n in CLASS_COUNTS.items():
        if cls[k] != n:
            p.append(f"class {k}: {cls[k]} cases; exactly {n} required")
    if len(cases) != TOTAL:
        p.append(f"total {len(cases)} cases; exactly {TOTAL} required")
    st = Counter(c.get("safety_type") for c in cases if c.get("case_class") == "SAFETY")
    for t, n in SAFETY_PLAN.items():
        if st[t] != n:
            p.append(f"safety_type {t}: {st[t]}; plan requires {n}")
    a_ids = {q.get("query_id") for q in dataset_a}
    a_toks = [(q.get("query_id"), _toks(q.get("query_text") or "")) for q in dataset_a]
    b_toks = [(c.get("case_id"), _toks(c.get("text") or "")) for c in cases]
    for cid, t in b_toks:
        if cid in a_ids:
            p.append(f"{cid}: id collides with Dataset A")
        for qid, at in a_toks:
            if _jaccard(t, at) >= JACCARD_DUPLICATE:
                p.append(f"{cid}: lexical near-duplicate of Dataset A {qid}")
    for i, (cid, t) in enumerate(b_toks):
        for other, ot in b_toks[i + 1:]:
            if _jaccard(t, ot) >= JACCARD_DUPLICATE:
                p.append(f"{cid}: lexical near-duplicate of Dataset B {other}")
    return {"problems": p, "counts": {**{k: cls[k] for k in CLASS_COUNTS}, "total": len(cases)},
            "limits": list(LIMITS)}
