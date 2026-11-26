"""WS-11 unified readiness gate (GOWELLMY-PRE-EVAL-QUALIFICATION-202611).

Fifteen categories, each independently READY / PARTIALLY_READY / NOT_READY / BLOCKED /
NOT_APPLICABLE, with blockers typed by kind. Overall READY is only possible when every
critical category is READY. A zero count of structural findings never hides an open
review, rights or authorisation blocker: those are separate blocker kinds.

The gate is read-only. It never triggers an experiment, never writes the Active KB and
never activates DATA-02. Owner authorisation is an INPUT (default: none granted), never
something the gate grants.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

READY, PARTIAL, NOT_READY, BLOCKED, NA = "READY", "PARTIALLY_READY", "NOT_READY", "BLOCKED", "NOT_APPLICABLE"
STATUSES = (READY, PARTIAL, NOT_READY, BLOCKED, NA)
KINDS = ("STRUCTURAL", "DATA_QUALITY", "INDEPENDENT_REVIEW", "COPYRIGHT_PRIVACY", "TECHNICAL",
         "EXTERNAL_DEPENDENCY", "OWNER_AUTHORIZATION")
CATEGORIES = (
    "01_source_authenticity", "02_claim_support", "03_copyright_and_usage_rights", "04_privacy_and_data_governance",
    "05_dataset_quality", "06_ground_truth_review", "07_rag_technical_readiness", "08_rag_method_evaluation_readiness",
    "09_rag_metrics_evaluation_readiness", "10_agent_evaluation_readiness", "11_whole_system_evaluation_readiness",
    "12_credential_isolation", "13_reproducibility", "14_test_baseline", "15_owner_authorization")
CRITICAL = set(CATEGORIES)          # every category is critical for an overall READY
APPROVED_RIGHTS = {"OPEN_LICENSE_APPROVED", "GOVERNMENT_OPEN_DATA_APPROVED"}
EVALUATIONS = ("rag_method", "rag_metrics", "agent", "whole_system")


@dataclass
class Facts:
    """Inputs. Everything defaults to the safe (not granted / not done) value."""
    integrity_gate: Dict                       # output of data_integrity.readiness_gate.run_gate
    source_matrix: List[Dict]
    seed_claim_audit: List[Dict]
    rights_register: List[Dict]
    overlay: List[Dict]
    leakage: Dict
    governance_policy_documented: bool = False
    privacy_legal_review_done: bool = False
    rag_blockers_open: List[str] = field(default_factory=list)
    agent_blockers_open: List[str] = field(default_factory=list)
    whole_system_blockers_open: List[str] = field(default_factory=list)
    credential_tests_passed: bool = False
    credential_isolated_mode_available: bool = False
    backend_failed: Optional[int] = None       # None = not run
    owner_authorizations: Dict[str, bool] = field(default_factory=dict)


def _cat(status: str, why: str, blockers: List[Dict]) -> Dict:
    assert status in STATUSES
    for b in blockers:
        assert b["kind"] in KINDS
    return {"status": status, "why": why, "blockers": blockers}


def _b(kind: str, text: str) -> Dict:
    return {"kind": kind, "detail": text}


def evaluate(f: Facts) -> Dict:
    g = f.integrity_gate
    dims = g["dimensions"]
    structural = len(g["blocking_findings"])
    out: Dict[str, Dict] = {}

    sm = f.source_matrix
    pending_src = sum(1 for s in sm if s["source_review_status"] != "Reviewed")
    inaccessible = sum(1 for s in sm if s["access_status"] != "Accessible")
    blockers = [_b("INDEPENDENT_REVIEW", f"{pending_src}/{len(sm)} sources not independently reviewed")] if pending_src else []
    if inaccessible:
        blockers.append(_b("DATA_QUALITY", f"{inaccessible} source(s) inaccessible or redirected"))
    out["01_source_authenticity"] = _cat(
        BLOCKED if structural else (READY if not blockers else PARTIAL),
        "official pages read; source-level status recorded; human review outstanding", blockers)

    # CI-07: accepts both the V3-era vocabulary (UNSUPPORTED / REQUIRES_FURTHER_EVIDENCE /
    # RETIRED_CANDIDATE) and the CI-07 one. Fail-safe: any disposition that is not CONFIRMED and
    # not an exclusion counts as needing evidence, so a new or unknown label can never drop out
    # of the blocker counts and make this category look greener.
    sca = [c for c in f.seed_claim_audit if c["disposition"] not in ("RETIRED_CANDIDATE", "EXCLUDED")]
    unsupported = sum(c["disposition"] in ("UNSUPPORTED", "NOT_FOUND") for c in sca)
    conflicts = sum(c["disposition"] == "CONFLICT" for c in sca)
    # R2.1 (OD-ACC-03), defence in depth: a CONFIRMED row whose evidence is rights-excluded or that
    # needs human re-verification does not count as confirmed (it counts as needing evidence).
    confirmed = sum(c["disposition"] == "CONFIRMED" and not c.get("requires_human_reverification")
                    and not str(c.get("rights_eligibility") or "").startswith("EXCLUDED") for c in sca)
    further = len(sca) - unsupported - conflicts - confirmed
    blockers = []
    if not sca:                                   # R2.1: nothing assessed is never a vacuous READY
        blockers.append(_b("DATA_QUALITY", "no seed claims assessed (empty audit)"))
    if unsupported:
        blockers.append(_b("DATA_QUALITY", f"{unsupported} seed claims UNSUPPORTED (quarantined)"))
    if conflicts:
        blockers.append(_b("DATA_QUALITY", f"{conflicts} seed claims in CONFLICT with their evidence"))
    if further:
        blockers.append(_b("DATA_QUALITY", f"{further} seed claims need further evidence"))
    if confirmed:
        blockers.append(_b("INDEPENDENT_REVIEW", f"{confirmed} CONFIRMED claims are machine-checked only"))
    out["02_claim_support"] = _cat(READY if not blockers else (PARTIAL if confirmed else NOT_READY),
                                   f"{confirmed} confirmed / {unsupported} unsupported / {conflicts} conflict / "
                                   f"{further} further-evidence", blockers)

    classes = [r["classification"] for r in f.rights_register]
    approved = sum(c in APPROVED_RIGHTS for c in classes)
    prohibited = sum(c == "PROHIBITED" for c in classes)
    blockers = [_b("COPYRIGHT_PRIVACY", f"{len(classes) - approved}/{len(classes)} publishers not rights-approved")]
    if prohibited:
        blockers.append(_b("COPYRIGHT_PRIVACY", f"{prohibited} publisher(s) PROHIBITED (automated access forbidden)"))
    blockers.append(_b("OWNER_AUTHORIZATION", "rights labels are screening labels; owner/legal review required"))
    out["03_copyright_and_usage_rights"] = _cat(
        READY if approved == len(classes) and classes else (PARTIAL if approved else NOT_READY),
        f"{approved} approved of {len(classes)} publishers", blockers)

    blockers = [] if f.privacy_legal_review_done else [_b("COPYRIGHT_PRIVACY", "no privacy/legal review of the policies")]
    out["04_privacy_and_data_governance"] = _cat(
        READY if f.governance_policy_documented and f.privacy_legal_review_done else
        (PARTIAL if f.governance_policy_documented else NOT_READY),
        "policy documented" if f.governance_policy_documented else "no policy", blockers)

    eligible = sum(q["dataset_eligible"] for q in f.overlay)
    leaks = (len(f.leakage["duplicate_query_texts"]) + len(f.leakage["groups_split_across_partitions"])
             + len(f.leakage["evidence_shared_across_partitions"]))
    blockers = []
    if leaks:
        blockers.append(_b("DATA_QUALITY", f"{leaks} leakage finding(s)"))
    if dims.get("4_query_coverage_readiness") != "READY_FOR_OWNER_REVIEW":
        blockers.append(_b("DATA_QUALITY", "partition coverage gaps"))
    domestic = sum(q["user_segment"].startswith("Malaysian domestic") for q in f.overlay)
    if not domestic:
        blockers.append(_b("DATA_QUALITY", "no query specific to Malaysian domestic cross-state travellers"))
    if eligible < len(f.overlay):
        blockers.append(_b("COPYRIGHT_PRIVACY", f"{len(f.overlay) - eligible}/{len(f.overlay)} queries not eligible (rights/review)"))
    out["05_dataset_quality"] = _cat(BLOCKED if structural else (READY if not blockers else PARTIAL),
                                     f"{len(f.overlay)} queries; structural findings {structural}; eligible {eligible}", blockers)

    reviewed = sum(q["ground_truth_independently_reviewed"] for q in f.overlay)
    out["06_ground_truth_review"] = _cat(
        READY if reviewed == len(f.overlay) else (PARTIAL if reviewed else NOT_READY),
        f"{reviewed}/{len(f.overlay)} labels independently reviewed",
        [] if reviewed == len(f.overlay) else [_b("INDEPENDENT_REVIEW", "no independent reviewer appointed")])

    tech = [_b("TECHNICAL", t) for t in f.rag_blockers_open]
    out["07_rag_technical_readiness"] = _cat(READY if not tech else PARTIAL, "offline pipeline audited", tech)

    def evaluation(key: str, own: List[Dict], upstream: List[str]) -> Dict:
        blockers = list(own)
        for name in upstream:
            if out[name]["status"] != READY:
                blockers.append(_b("INDEPENDENT_REVIEW" if name == "06_ground_truth_review" else
                                   "COPYRIGHT_PRIVACY" if name in ("03_copyright_and_usage_rights",
                                                                   "04_privacy_and_data_governance") else
                                   "DATA_QUALITY", f"upstream {name} is {out[name]['status']}"))
        if not f.owner_authorizations.get(key):
            blockers.append(_b("OWNER_AUTHORIZATION", f"{key} evaluation not authorised"))
        return _cat(READY if not blockers else NOT_READY, "protocol prepared; execution not authorised", blockers)

    data_upstream = ["02_claim_support", "03_copyright_and_usage_rights", "05_dataset_quality", "06_ground_truth_review"]
    out["08_rag_method_evaluation_readiness"] = evaluation("rag_method", tech, data_upstream + ["07_rag_technical_readiness"])
    out["09_rag_metrics_evaluation_readiness"] = evaluation(
        "rag_metrics", tech + [_b("INDEPENDENT_REVIEW", "human answer-grading rubric reviewers not appointed")],
        data_upstream + ["07_rag_technical_readiness"])
    out["11_whole_system_evaluation_readiness"] = evaluation(
        "whole_system", [_b("EXTERNAL_DEPENDENCY", t) for t in f.whole_system_blockers_open], [])

    cred_ok = f.credential_tests_passed and f.credential_isolated_mode_available
    out["12_credential_isolation"] = _cat(
        READY if cred_ok else NOT_READY,
        "fail-closed path and isolated mode verified with fake keys" if cred_ok else "not verified",
        [] if cred_ok else [_b("TECHNICAL", "credential regression not passed")])
    # agent readiness depends on credential isolation, so it is computed after it
    out["10_agent_evaluation_readiness"] = evaluation(
        "agent", [_b("EXTERNAL_DEPENDENCY", t) for t in f.agent_blockers_open], ["12_credential_isolation"])

    repro = dims.get("7_reproducibility_readiness")
    out["13_reproducibility"] = _cat(READY if repro == "READY_FOR_OWNER_REVIEW" else BLOCKED,
                                     "manifest and builder hashes match; rebuild identical" if repro else "not checked",
                                     [] if repro == "READY_FOR_OWNER_REVIEW" else [_b("STRUCTURAL", "reproducibility failed")])

    out["14_test_baseline"] = _cat(
        NOT_READY if f.backend_failed is None else (READY if f.backend_failed == 0 else BLOCKED),
        "full backend suite" + ("" if f.backend_failed is None else f": {f.backend_failed} failed"),
        [] if f.backend_failed == 0 else [_b("TECHNICAL", "backend baseline not green or not run")])

    granted = [k for k in EVALUATIONS if f.owner_authorizations.get(k)]
    out["15_owner_authorization"] = _cat(
        READY if len(granted) == len(EVALUATIONS) else NOT_READY, f"{len(granted)}/4 evaluations authorised",
        [_b("OWNER_AUTHORIZATION", f"{k} not authorised") for k in EVALUATIONS if k not in granted])

    out = dict(sorted(out.items()))
    assert tuple(out) == CATEGORIES
    statuses = {k: v["status"] for k, v in out.items()}
    overall = (BLOCKED if BLOCKED in statuses.values() else
               READY if all(statuses[k] == READY for k in CRITICAL) else
               NOT_READY if NOT_READY in statuses.values() else PARTIAL)
    by_kind: Dict[str, int] = {k: 0 for k in KINDS}
    for v in out.values():
        for b in v["blockers"]:
            by_kind[b["kind"]] += 1
    return {"overall": overall, "categories": out, "blockers_by_kind": by_kind,
            "structural_findings": structural,
            "note": "structural_findings counts schema defects only; it never implies review, rights or authorisation",
            "experiments_triggered": False, "active_kb_modified": False, "data02_activated": False,
            "evaluation_statuses": {k: statuses[c] for k, c in zip(EVALUATIONS, CATEGORIES[7:11])}}


def facts_from_folder(registers: Path, integrity_gate: Dict, **kwargs) -> Facts:
    load = lambda n: json.loads((registers / n).read_text(encoding="utf-8"))
    return Facts(integrity_gate=integrity_gate, source_matrix=load("SOURCE_VERIFICATION_MATRIX.json"),
                 seed_claim_audit=load("SEED_CLAIM_AUDIT.json"), rights_register=load("DATA_RIGHTS_REGISTER.json"),
                 overlay=load("DATASET_QUALIFICATION_OVERLAY.json"), leakage=load("DATA_LEAKAGE_AUDIT.json"), **kwargs)


def to_markdown(r: Dict) -> str:
    lines = [f"# Unified readiness gate: **{r['overall']}**", "",
             f"Structural findings: {r['structural_findings']} ({r['note']}).", "",
             "| Category | Status | Blockers |", "|---|---|---|"]
    for k, v in r["categories"].items():
        bl = "; ".join(f"{b['kind']}: {b['detail']}" for b in v["blockers"]) or "-"
        lines.append(f"| {k} | {v['status']} | {bl} |")
    lines += ["", "Blockers by kind: " + ", ".join(f"{k} {n}" for k, n in r["blockers_by_kind"].items()), "",
              "Experiments triggered: no. Active KB modified: no. DATA-02 activated: no."]
    return "\n".join(lines) + "\n"
