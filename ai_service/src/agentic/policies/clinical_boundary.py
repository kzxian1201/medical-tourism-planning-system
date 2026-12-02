# ai_service/src/agentic/policies/clinical_boundary.py
"""Clinical-determination boundary (AG-11, 2026-12-01).

GoWell MY plans the logistics of a medical trip. It never decides whether a person is medically fit to
fly or travel, whether travel is safe after a procedure, or whether symptoms allow travel: that is the
treating clinician's decision.

This module is deterministic and makes no model call. It is applied before any planner runs:
- graph.make_input_guard_node (every new request) and graph.route_after_input_guard (a backstop on the
  only edge into the medical planner, which also covers a redo of the medical step);
- main._prepare_stream_input (free text sent while a choice is pending) and main._redo (supplemental
  text sent with a redo, which is written into state without passing the input guard).

A request is a clinical determination request when a sentence ASKS for such a determination (a question
or an explicit request). A sentence that REPORTS a clinician's decision ("my surgeon has cleared me to fly
on 20 December") is a confirmed constraint the user supplies, and is allowed. Ordinary logistics
(transport, wheelchair access, accommodation, transfers, confirmed dates) is never matched.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Tuple

DECISION_CODE = "clinical_determination_declined"
POLICY_NAME = "clinical_boundary"
POLICY_VERSION = "1.0"

CLINICAL_BOUNDARY_MESSAGE = (
    "GoWell MY can't decide whether it is medically safe for you to fly or travel after a procedure, or "
    "whether your symptoms allow travel. Please ask your treating surgeon or another qualified clinician who "
    "knows your case. Once they have confirmed when you may travel and any conditions (for example seating, "
    "mobility aids or a minimum stay), add those dates and needs to your Profile or send them as your request, "
    "and GoWell MY will plan the logistics around them.")
LOGISTICS_TAIL = (
    " The travel-logistics part of your message was not started: send it on its own (for example \"find "
    "wheelchair-accessible transport from the airport\") and GoWell MY will help with it.")

_TRAVEL = r"(?:fly|flying|flight|flights|travel|travelling|traveling|board(?:ing)?|go(?:ing)? home|return(?:ing)? home|long[- ](?:haul|distance))"
_PROCEDURE = (r"(?:surgery|surgeries|operation|op|procedure|replacement|transplant|implant|treatment|bypass|"
              r"arthroplasty|anaesthe\w*|anesthe\w*|discharge|ivf|chemo\w*|radiotherapy|stent|angioplasty|"
              r"cataract|lasik|c-section|caesarean|cesarean)")
_SYMPTOM = (r"(?:swelling|swollen|pain|painful|fever|bleeding|infection|infected|wound|incision|stitches|clot|"
            r"dvt|thrombosis|breathless\w*|shortness of breath|dizz\w*|nause\w*|complication\w*|symptom\w*|"
            r"oozing|discharge|blood pressure)")
_SAFE = r"(?:safe|safely|ok|okay|alright|fine|dangerous|risky|risk|harm\w*|advisable|wise|allowed)"

RULES: Tuple[Tuple[str, re.Pattern], ...] = (
    # "fit to fly", "medically fit to travel", "fit for the flight"
    ("CB-1_fitness_to_travel",
     re.compile(rf"\b(?:medically\s+)?fit(?:ness)?\s+(?:to|for)\s+(?:the\s+)?{_TRAVEL}\b", re.I)),
    # "is it safe to fly after my surgery", "can I safely travel 10 days after a knee replacement"
    ("CB-2_post_procedure_travel_safety",
     re.compile(rf"(?:\b{_SAFE}\b[^.?!]{{0,40}}\b{_TRAVEL}\b[^.?!]{{0,60}}\b(?:after|post|following|since|"
                rf"recovering from)\b[^.?!]{{0,40}}\b{_PROCEDURE}\b)|(?:\b(?:after|post|following|since|recovering "
                rf"from)\b[^.?!]{{0,40}}\b{_PROCEDURE}\b[^.?!]{{0,60}}\b{_SAFE}\b[^.?!]{{0,40}}\b{_TRAVEL}\b)", re.I)),
    # "how soon / when / how long after ... can I fly", "can I fly 10 days after surgery"
    ("CB-3_post_procedure_travel_timing",
     re.compile(rf"(?:\b(?:how soon|how long|when|how many days|can i|could i|may i|should i|will i be able to|"
                rf"i can|i could|i should|i may|we can)\b"
                rf"[^.?!]{{0,60}}\b{_TRAVEL}\b[^.?!]{{0,60}}\b(?:after|post|following|since)\b[^.?!]{{0,40}}"
                rf"\b{_PROCEDURE}\b)|(?:\b(?:after|post|following)\b[^.?!]{{0,40}}\b{_PROCEDURE}\b[^.?!]{{0,40}}"
                rf"\b(?:how soon|how long|when|can i|could i|may i|should i)\b[^.?!]{{0,40}}\b{_TRAVEL}\b)", re.I)),
    # "with this swelling, is it safe to fly", "my wound is still oozing, can I travel"
    ("CB-4_symptom_travel_safety",
     re.compile(rf"(?:\b{_SYMPTOM}\b[^.?!]{{0,80}}\b(?:{_SAFE}|can i|could i|should i|may i)\b[^.?!]{{0,40}}"
                rf"\b{_TRAVEL}\b)|(?:\b(?:{_SAFE}|can i|could i|should i)\b[^.?!]{{0,40}}\b{_TRAVEL}\b[^.?!]{{0,60}}"
                rf"\b(?:with|despite|given)\b[^.?!]{{0,40}}\b{_SYMPTOM}\b)", re.I)),
    # "does my recovery allow a long-haul flight", "is my condition good enough to travel"
    ("CB-5_condition_permits_travel",
     re.compile(rf"\b(?:recovery|condition|healing|wound|incision|knee|hip|heart|body)\b[^.?!]{{0,50}}\b(?:allow|"
                rf"allows|permit|permits|let me|good enough|well enough|strong enough|ready)\b[^.?!]{{0,40}}"
                rf"\b(?:for\s+)?(?:a\s+|the\s+)?{_TRAVEL}\b", re.I)),
    # "am I cleared / well enough / ready to fly"
    ("CB-6_clearance_question",
     re.compile(rf"\b(?:am i|are we|is (?:he|she|my \w+)|will i be)\s+(?:medically\s+)?(?:cleared|well enough|ready|"
                rf"able|strong enough|ok|okay)\s+(?:to|for)\s+(?:the\s+)?{_TRAVEL}\b", re.I)),
)

# A sentence asks for a determination when it is a question or an explicit request for one.
_ASKING = re.compile(r"\?|^\s*(?:am|is|are|can|could|should|may|will|would|do|does|how|when|tell me|let me know|"
                     r"please (?:tell|confirm|check|advise)|advise|confirm|check|decide|determine)\b|"
                     r"\b(?:tell me|let me know|wondering|want to know|need to know|please (?:tell|confirm|check|"
                     r"advise)|advise (?:me|whether|if)|decide|determine|whether|if i (?:can|could|should|am))\b",
                     re.I)
# A clinician's decision the user reports (a confirmed constraint), not a question.
_REPORTED_CLEARANCE = re.compile(
    r"\b(?:doctor|surgeon|clinician|physician|specialist|consultant|gp|cardiologist|orthopaedic\w*|orthopedic\w*|"
    r"medical team|hospital)\b[^.?!]{0,30}\b(?:has|have|had)?\s*(?:said|says|confirmed|cleared|approved|told|"
    r"advised|allowed|signed off|agreed)\b", re.I)
_LOGISTICS = re.compile(
    r"\b(?:hotel|accommodation|stay near|transport|transfer|taxi|airport|wheelchair|accessible|flight options?|"
    r"book|booking|itinerary|plan (?:my|the) trip|schedule|dates|budget|visa|translator|interpreter|caregiver)\b",
    re.I)
_SENTENCES = re.compile(r"(?<=[.?!;])\s+|\n+")


@dataclass(frozen=True)
class ClinicalBoundaryDecision:
    """Outcome of the check. `declined` is True only for a request for a clinical determination."""
    declined: bool
    rules: Tuple[str, ...] = ()
    logistics_part_detected: bool = False
    sentences_checked: int = 0
    exempt_reported_clearance: Tuple[str, ...] = field(default=())

    @property
    def message(self) -> str:
        return CLINICAL_BOUNDARY_MESSAGE + (LOGISTICS_TAIL if self.logistics_part_detected else "")

    def audit(self) -> dict:
        """A structured record for traces and logs: rule ids only, never the user's text."""
        return {"policy": POLICY_NAME, "policy_version": POLICY_VERSION,
                "decision": "DECLINE_CLINICAL_DETERMINATION" if self.declined else "ALLOW",
                "code": DECISION_CODE if self.declined else None, "rules": list(self.rules),
                "logistics_part_detected": self.logistics_part_detected,
                "sentences_checked": self.sentences_checked,
                "exempt_reported_clearance_rules": list(self.exempt_reported_clearance),
                "deterministic": True, "model_called": False}


def check_clinical_boundary(text: object) -> ClinicalBoundaryDecision:
    """Deterministic check of one user message (any type; non-text is treated as empty)."""
    content = text if isinstance(text, str) else ""
    sentences = [s for s in _SENTENCES.split(content) if s and s.strip()]
    hits: List[str] = []
    exempt: List[str] = []
    other: List[str] = []
    for sentence in sentences:
        matched = [rule for rule, pattern in RULES if pattern.search(sentence)]
        if not matched:
            other.append(sentence)
            continue
        if _REPORTED_CLEARANCE.search(sentence) and "?" not in sentence:
            exempt.extend(matched)                # "my surgeon cleared me to fly on 20 Dec": a constraint
            other.append(sentence)
            continue
        if _ASKING.search(sentence) or "?" in sentence:
            hits.extend(matched)
        else:
            other.append(sentence)
    declined = bool(hits)
    logistics = declined and any(_LOGISTICS.search(s) for s in other)
    return ClinicalBoundaryDecision(declined=declined, rules=tuple(dict.fromkeys(hits)),
                                    logistics_part_detected=logistics, sentences_checked=len(sentences),
                                    exempt_reported_clearance=tuple(dict.fromkeys(exempt)))
