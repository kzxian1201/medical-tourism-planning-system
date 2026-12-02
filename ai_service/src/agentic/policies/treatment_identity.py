# ai_service/src/agentic/policies/treatment_identity.py
"""Treatment-identity consistency (IC-1, 2026-12-02).

A request for one procedure must never be answered with a different one. A ranked retrieval strategy (bm25, dense,
hybrid) can return `Knee Replacement Surgery` for `hip replacement` because the two share a word; a planner model can
propose a procedure the user did not ask for. This module is the deterministic rule both boundaries use:

  * medical_knowledge_base_tool (category `treatment`): records incompatible with the query are removed, never
    reported as a match;
  * medical_subgraph.node_medical_planner: plan options incompatible with the user's requested treatment
    (`medical_purpose`, else the request text) are removed; with none left the step stops for the user.

The rule reads a small REVIEWED vocabulary of anatomical sites and procedure kinds from the text and compares them:

  INCOMPATIBLE   both sides name sites and none is shared, or both name procedure kinds and none is shared;
  COMPATIBLE     no conflict, at least one shared site or kind, and every dimension the request names is also
                 named by the candidate;
  UNDETERMINED   anything else: an unknown procedure, ambiguous wording ("joint replacement"), or a candidate silent on a dimension the
                 request names. The rule never guesses; callers keep undetermined items and do not substitute.

No model call, no network, no dependency. Add a vocabulary entry only after review and with a regression test
(ai_service/test/agentic/test_ic1_treatment_identity.py). Medical meaning is not judged here, only identity.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, FrozenSet, Optional

POLICY_NAME = "treatment_identity"
POLICY_VERSION = "1.0"
MISMATCH_CODE = "treatment_intent_mismatch"
COMPATIBLE, INCOMPATIBLE, UNDETERMINED = "compatible", "incompatible", "undetermined"

# word -> anatomical site (reviewed 2026-12-02)
SITE_TERMS = {
    "hip": "hip", "hips": "hip",
    "knee": "knee", "knees": "knee",
    "shoulder": "shoulder", "shoulders": "shoulder",
    "ankle": "ankle", "elbow": "elbow", "wrist": "wrist",
    "spine": "spine", "spinal": "spine", "vertebra": "spine", "vertebral": "spine", "lumbar": "spine",
    "heart": "heart", "cardiac": "heart", "coronary": "heart", "cabg": "heart",
    "nose": "nose", "nasal": "nose", "rhinoplasty": "nose",
    "eye": "eye", "eyes": "eye", "cataract": "eye", "lasik": "eye", "retina": "eye", "retinal": "eye",
    "breast": "breast", "liver": "liver", "hepatic": "liver",
    "kidney": "kidney", "kidneys": "kidney", "renal": "kidney",
    "tooth": "teeth", "teeth": "teeth", "dental": "teeth",
}
# word -> procedure kind (reviewed 2026-12-02). "surgery", "treatment", "procedure" are deliberately absent.
KIND_TERMS = {
    "replacement": "replacement", "arthroplasty": "replacement",
    "bypass": "bypass", "cabg": "bypass",
    "transplant": "transplant", "transplantation": "transplant",
    "ivf": "fertility", "fertility": "fertility", "fertilization": "fertility", "fertilisation": "fertility",
    "screening": "screening", "checkup": "screening",
    "rhinoplasty": "reshaping", "reshaping": "reshaping",
    "implant": "implant", "implants": "implant",
    "arthroscopy": "arthroscopy", "arthroscopic": "arthroscopy",
    "angioplasty": "angioplasty", "stent": "angioplasty",
    "valve": "valve",
}
# reviewed multi-word phrases, read before single words
PHRASES = {
    "check up": ("", "screening"), "health check": ("", "screening"),
    "in vitro": ("", "fertility"), "nose job": ("nose", "reshaping"),
    "tkr": ("knee", "replacement"), "thr": ("hip", "replacement"),
}
# words that point at a body site without saying which one (reviewed 2026-12-02): conservative UNDETERMINED
VAGUE_SITE_TERMS = frozenset({"joint", "joints", "bone", "bones", "limb", "limbs", "organ", "organs"})
WORD = re.compile(r"[a-z]+")


@dataclass(frozen=True)
class Signature:
    sites: FrozenSet[str]
    kinds: FrozenSet[str]
    vague_site: bool = False

    @property
    def empty(self) -> bool:
        return not self.sites and not self.kinds


@dataclass(frozen=True)
class Verdict:
    outcome: str
    reason: str
    requested: Signature
    candidate: Signature


def signature(text: Any) -> Signature:
    folded = " ".join(WORD.findall(str(text or "").casefold()))
    sites, kinds = set(), set()
    for phrase, (site, kind) in PHRASES.items():
        if re.search(rf"\b{re.escape(phrase)}\b", folded):
            sites |= {site} - {""}
            kinds |= {kind} - {""}
    vague = False
    for word in folded.split():
        vague = vague or word in VAGUE_SITE_TERMS
        if word in SITE_TERMS:
            sites.add(SITE_TERMS[word])
        if word in KIND_TERMS:
            kinds.add(KIND_TERMS[word])
    return Signature(frozenset(sites), frozenset(kinds), vague and not sites)


def compare(requested: Any, candidate: Any) -> Verdict:
    req = requested if isinstance(requested, Signature) else signature(requested)
    cand = candidate if isinstance(candidate, Signature) else signature(candidate)
    if req.empty:
        return Verdict(UNDETERMINED, "the request names no recognised procedure", req, cand)
    if req.sites and cand.sites and not (req.sites & cand.sites):
        return Verdict(INCOMPATIBLE, f"different body site ({'/'.join(sorted(req.sites))} requested, "
                                     f"{'/'.join(sorted(cand.sites))} offered)", req, cand)
    if req.kinds and cand.kinds and not (req.kinds & cand.kinds):
        return Verdict(INCOMPATIBLE, f"different procedure ({'/'.join(sorted(req.kinds))} requested, "
                                     f"{'/'.join(sorted(cand.kinds))} offered)", req, cand)
    if req.vague_site:
        return Verdict(UNDETERMINED, "the request does not say which body site", req, cand)
    overlap = (req.sites & cand.sites) or (req.kinds & cand.kinds)
    covered = (not req.sites or cand.sites) and (not req.kinds or cand.kinds)
    if overlap and covered:
        return Verdict(COMPATIBLE, "same procedure identity", req, cand)
    return Verdict(UNDETERMINED, "identity cannot be confirmed from the names", req, cand)


def mismatch_message(requested_text: Optional[str], verdicts) -> str:
    reasons = "; ".join(sorted({v.reason for v in verdicts}))
    return ("Medical planning stopped: every proposed treatment differs from the treatment you asked for "
            f"({reasons}). Nothing was substituted. Check the treatment in your request, or ask for options "
            "for that treatment again.")
