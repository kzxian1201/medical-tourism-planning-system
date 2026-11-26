"""Unified evidence-integrity and dataset-readiness gate (Phase 8 WS-D, 2026-11-25).

Source Registry -> Evidence Records -> Candidate Dataset -> this gate -> Owner review.

Offline and read-only. It reuses integrity.py's reference check and status vocabulary.
It never activates anything: a READY_FOR_OWNER_REVIEW dimension means only that the
item can be put in front of the owner. It is NOT authorisation for formal experiments,
it does NOT activate DATA-02, and it does NOT make any label ground truth.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .integrity import reference_problem

READY, PARTIAL, NOT_READY, BLOCKED = "READY_FOR_OWNER_REVIEW", "PARTIALLY_READY", "NOT_READY", "BLOCKED"
ACCESS = {"Accessible", "Inaccessible", "Restricted"}
SOURCE_STATUS = {"Verified", "Partially Verified", "Unverified"}
SOURCE_TYPES = {"Official", "Regulatory", "Secondary"}
ANSWERABLE = {"Answerable", "Partially Answerable", "Not in KB", "Insufficient Evidence"}
AMBIGUITY = {"Clear", "Ambiguous", "Requires Clarification"}
PROVENANCE = {"Evidence-backed", "Provisional", "Synthetic"}
CATEGORIES = {"Hospital", "Treatment", "Doctor", "Visa", "Recovery", "Price", "Logistics"}
SOURCE_FIELDS = ("source_id", "entity_id", "entity_type", "source_name", "source_owner", "source_url", "source_type",
                 "country", "relevant_claims", "evidence_excerpt", "evidence_location", "publication_date",
                 "last_updated_date", "accessed_at", "access_status", "verification_status", "verification_method",
                 "limitations", "reviewer_status", "reviewer_identity")
QUERY_FIELDS = ("query_id", "query_text", "query_category", "expected_entity_ids", "expected_source_ids",
                "expected_evidence_ids", "relevance_labels", "answerable_status", "expected_answer_points",
                "ambiguity_status", "provenance_status", "reviewer_status", "reviewer_notes", "dataset_version", "created_at")
EVIDENCE_FIELDS = ("evidence_id", "source_id", "entity_id", "claim", "source_location", "evidence_excerpt",
                   "evidence_verification_status", "validity_period", "limitations")
_INTERVAL = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z(/\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)?")
OWNER_UNKNOWN = ("not determined", "not stated", "not explicitly stated")


@dataclass
class GateFinding:
    check: str                  # A_source | B_traceability | C_dataset | D_reproducibility
    code: str
    item: str
    detail: str
    blocking: bool


@dataclass
class GateResult:
    findings: List[GateFinding] = field(default_factory=list)

    def add(self, check: str, code: str, item: str, detail: str, blocking: bool) -> None:
        self.findings.append(GateFinding(check, code, item, detail, blocking))

    def blocking(self, check: Optional[str] = None) -> List[GateFinding]:
        return [f for f in self.findings if f.blocking and (check is None or f.check == check)]


def _load(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[0-9a-z]+", (text or "").casefold()))


def _jaccard(a: str, b: str) -> float:
    x, y = set(_norm(a).split()), set(_norm(b).split())
    return len(x & y) / len(x | y) if x | y else 0.0


def _missing(record: Dict[str, Any], fields: Iterable[str]) -> List[str]:
    return [f for f in fields if f not in record]


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

def check_sources(sources: List[Dict[str, Any]], res: GateResult) -> None:
    seen = set()
    for s in sources:
        sid = s.get("source_id") or "<no id>"
        for f in _missing(s, SOURCE_FIELDS):
            res.add("A_source", "SCHEMA_FIELD_MISSING", sid, f"missing field {f}", True)
        if sid in seen:
            res.add("A_source", "DUPLICATE_SOURCE_ID", sid, "duplicate source_id", True)
        seen.add(sid)
        problem = reference_problem(s.get("source_url"))
        if problem:
            res.add("A_source", problem, sid, "source_url is not a well-formed external URL", True)
        if s.get("access_status") not in ACCESS:
            res.add("A_source", "BAD_ACCESS_STATUS", sid, "access_status not in the allowed set", True)
        if s.get("verification_status") not in SOURCE_STATUS:
            res.add("A_source", "BAD_VERIFICATION_STATUS", sid, "verification_status not in the allowed set", True)
        if s.get("source_type") not in SOURCE_TYPES:
            res.add("A_source", "BAD_SOURCE_TYPE", sid, "source_type not in the allowed set", True)
        if not isinstance(s.get("accessed_at"), str) or not _INTERVAL.fullmatch(s.get("accessed_at") or ""):
            res.add("A_source", "MISSING_ACCESS_TIMESTAMP", sid, "accessed_at missing or not ISO-8601 UTC", True)
        owner = (s.get("source_owner") or "").strip()
        owner_known = bool(owner) and not owner.lower().startswith(OWNER_UNKNOWN)
        if not owner:
            res.add("A_source", "OWNER_NOT_RECORDED", sid, "source_owner empty", True)
        elif not owner_known:
            res.add("A_source", "OWNER_NOT_STATED_ON_SOURCE", sid, "owner not stated on the page", False)
        status = s.get("verification_status")
        if status == "Verified" and (s.get("access_status") != "Accessible" or not owner_known):
            res.add("A_source", "VERIFIED_WITHOUT_BASIS", sid,
                    "Verified requires an accessible page with its owner stated", True)
        if s.get("access_status") != "Accessible" and status != "Unverified":
            res.add("A_source", "INACCESSIBLE_NOT_UNVERIFIED", sid, "an inaccessible source must be Unverified", True)
        if s.get("evidence_excerpt") and not s.get("evidence_location"):
            res.add("A_source", "EVIDENCE_LOCATION_MISSING", sid, "excerpt without location", True)
        if not s.get("publication_date") and not s.get("last_updated_date"):
            res.add("A_source", "UNDATED_SOURCE", sid, "no publication or last-updated date on the source", False)
        if s.get("reviewer_status") == "Reviewed" and not s.get("reviewer_identity"):
            res.add("A_source", "REVIEW_WITHOUT_REVIEWER", sid, "Reviewed with no recorded reviewer", True)
        if s.get("reviewer_status") != "Reviewed" and s.get("reviewer_identity"):
            res.add("A_source", "REVIEWER_WITHOUT_REVIEW", sid, "reviewer identity recorded but not reviewed", True)


def check_traceability(sources: List[Dict[str, Any]], evidence: List[Dict[str, Any]], entities: set,
                       res: GateResult) -> None:
    by_id = {s.get("source_id"): s for s in sources}
    seen = set()
    for e in evidence:
        eid = e.get("evidence_id") or "<no id>"
        for f in _missing(e, EVIDENCE_FIELDS):
            res.add("B_traceability", "SCHEMA_FIELD_MISSING", eid, f"missing field {f}", True)
        if eid in seen:
            res.add("B_traceability", "DUPLICATE_EVIDENCE_ID", eid, "duplicate evidence_id", True)
        seen.add(eid)
        src = by_id.get(e.get("source_id"))
        if src is None:
            res.add("B_traceability", "EVIDENCE_SOURCE_MISSING", eid, "evidence references no registry source", True)
            continue
        if e.get("entity_id") not in entities:
            res.add("B_traceability", "UNKNOWN_ENTITY", eid, "entity not in the entity list", True)
        status = e.get("evidence_verification_status")
        if status not in SOURCE_STATUS:
            res.add("B_traceability", "BAD_EVIDENCE_STATUS", eid, "status not in the allowed set", True)
        if status in ("Verified", "Partially Verified"):
            if not e.get("evidence_excerpt") or not e.get("source_location"):
                res.add("B_traceability", "EVIDENCE_WITHOUT_EXCERPT", eid, "verified evidence needs excerpt and location", True)
            if src.get("access_status") != "Accessible":
                res.add("B_traceability", "EVIDENCE_FROM_INACCESSIBLE_SOURCE", eid, "source was not accessible", True)
        if status == "Verified" and e.get("support") == "weak":
            res.add("B_traceability", "WEAK_SUPPORT_MARKED_VERIFIED", eid, "weak support cannot be Verified", True)
        if src.get("entity_type") == "Recovery" or e.get("entity_id", "").startswith("treatment"):
            if src.get("entity_type") == "Recovery":
                res.add("B_traceability", "RECOVERY_EVIDENCE_NEEDS_CLINICAL_REVIEW", eid,
                        "general recovery guidance; not individual, not a recovery-registry entry", False)


def check_claims(claim_checks: List[Dict[str, Any]], res: GateResult) -> None:
    for c in claim_checks:
        if c.get("result") in ("NOT_FOUND", "NOT_CHECKED"):
            res.add("B_traceability", f"CLAIM_{c['result']}", c.get("source_id") or c.get("entity_id") or "-",
                    c.get("claim", ""), False)


def check_dataset(partitions: Dict[str, List[Dict[str, Any]]], evidence: List[Dict[str, Any]],
                  sources: List[Dict[str, Any]], entities: set, res: GateResult) -> Dict[str, Any]:
    ev = {e["evidence_id"]: e for e in evidence}
    src_ids = {s["source_id"] for s in sources}
    seen, group_part, text_part = set(), {}, []
    for part, rows in partitions.items():
        for q in rows:
            qid = q.get("query_id") or "<no id>"
            for f in _missing(q, QUERY_FIELDS):
                res.add("C_dataset", "SCHEMA_FIELD_MISSING", qid, f"missing field {f}", True)
            if qid in seen:
                res.add("C_dataset", "DUPLICATE_QUERY_ID", qid, "duplicate query_id", True)
            seen.add(qid)
            if q.get("partition") not in (None, part):
                res.add("C_dataset", "PARTITION_MISMATCH", qid, "record partition differs from its file", True)
            for key, allowed in (("answerable_status", ANSWERABLE), ("ambiguity_status", AMBIGUITY),
                                 ("provenance_status", PROVENANCE), ("query_category", CATEGORIES)):
                if q.get(key) not in allowed:
                    res.add("C_dataset", "BAD_ENUM", qid, f"{key} not in the allowed set", True)
            for e in q.get("expected_evidence_ids") or []:
                if e not in ev:
                    res.add("C_dataset", "BROKEN_EVIDENCE_REF", qid, f"unknown evidence {e}", True)
            for s in q.get("expected_source_ids") or []:
                if s not in src_ids:
                    res.add("C_dataset", "BROKEN_SOURCE_REF", qid, f"unknown source {s}", True)
            for ent in (q.get("expected_entity_ids") or []) + (q.get("forbidden_entity_ids") or []):
                if ent not in entities:
                    res.add("C_dataset", "UNKNOWN_ENTITY", qid, f"unknown entity {ent}", True)
            if set(q.get("expected_entity_ids") or []) & set(q.get("forbidden_entity_ids") or []):
                res.add("C_dataset", "EXPECTED_AND_FORBIDDEN", qid, "an entity is both expected and forbidden", True)
            evs = q.get("expected_evidence_ids") or []
            if q.get("answerable_status") == "Answerable" and not evs:
                res.add("C_dataset", "ANSWERABLE_WITHOUT_EVIDENCE", qid, "Answerable needs evidence", True)
            if q.get("provenance_status") == "Evidence-backed" and (
                    not evs or any(ev.get(e, {}).get("evidence_verification_status") != "Verified" for e in evs)):
                res.add("C_dataset", "EVIDENCE_BACKED_WITHOUT_VERIFIED_EVIDENCE", qid, "label claims more than its evidence", True)
            if q.get("synthetic") is True or q.get("provenance_status") == "Synthetic":
                res.add("C_dataset", "SYNTHETIC_IN_REAL_PARTITION", qid, "synthetic record in a real-world partition", True)
            if q.get("reviewer_status") == "Reviewed":
                res.add("C_dataset", "REVIEWED_WITHOUT_RECORDED_REVIEW", qid,
                        "no independent review is recorded for this dataset version", True)
            for lab in q.get("relevance_labels") or []:
                if lab.get("label_status") not in ("PROVISIONAL", "REVIEWED"):
                    res.add("C_dataset", "BAD_LABEL_STATUS", qid, "label_status not allowed", True)
            group = q.get("query_group")
            if group:
                if group in group_part and group_part[group] != part:
                    res.add("C_dataset", "PARTITION_LEAKAGE_GROUP", qid, f"group {group} split across partitions", True)
                group_part.setdefault(group, part)
            text_part.append((part, qid, q.get("query_text", ""), group))
    for i, (p1, q1, t1, g1) in enumerate(text_part):
        for p2, q2, t2, g2 in text_part[i + 1:]:
            if p1 != p2 and (_norm(t1) == _norm(t2) or _jaccard(t1, t2) >= 0.8):
                res.add("C_dataset", "PARTITION_LEAKAGE_TEXT", f"{q1}/{q2}", "identical or near-identical across partitions", True)
    coverage = {}
    for part, rows in partitions.items():
        cats = {q.get("query_category") for q in rows}
        coverage[part] = {"queries": len(rows), "categories": sorted(c for c in cats if c),
                          "missing_categories": sorted(CATEGORIES - cats),
                          "answerable_statuses": sorted({q.get("answerable_status") for q in rows})}
        for missing in sorted(CATEGORIES - cats):
            res.add("C_dataset", "PARTITION_CATEGORY_GAP", part, f"no {missing} query", False)
    return coverage


def check_reproducibility(folder: Path, res: GateResult) -> Dict[str, Any]:
    manifest = _load(folder / "manifest.json")
    mismatched = []
    for name, digest in manifest.get("files", {}).items():
        path = folder / name
        actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
        if actual != digest:
            mismatched.append(name)
            res.add("D_reproducibility", "MANIFEST_HASH_MISMATCH", name, "file differs from its manifest hash", True)
    builder = folder / manifest.get("builder", "")
    if not builder.exists() or hashlib.sha256(builder.read_bytes()).hexdigest() != manifest.get("builder_sha256"):
        res.add("D_reproducibility", "BUILDER_HASH_MISMATCH", "builder", "builder differs from the manifest", True)
    if not manifest.get("partition_seed"):
        res.add("D_reproducibility", "NO_PARTITION_SEED", "manifest", "partition seed not recorded", True)
    return {"manifest_files": len(manifest.get("files", {})), "mismatched": mismatched,
            "partition_seed": manifest.get("partition_seed")}


# ---------------------------------------------------------------------------
# Gate
# ---------------------------------------------------------------------------

def run_gate(folder: Path) -> Dict[str, Any]:
    folder = Path(folder)
    sources = _load(folder / "source_registry.json")
    evidence = _load(folder / "evidence_records.json")
    claim_checks = _load(folder / "claim_checks.json")
    parts = {p: _load(folder / f"queries_{p}.json") for p in ("dev", "validation", "test")}
    # The authoritative entity list is the manifest's (declared by the builder), never the
    # queries themselves: a query can't make its own entity valid.
    res = GateResult()
    entities = set(_load(folder / "manifest.json").get("entities") or [])
    if not entities:
        res.add("C_dataset", "NO_ENTITY_LIST", "manifest", "manifest declares no entity list", True)
    for s in sources:
        if s.get("entity_id") not in entities:
            res.add("A_source", "UNKNOWN_ENTITY", s.get("source_id", "-"), "source entity not in the entity list", True)
    check_sources(sources, res)
    check_traceability(sources, evidence, entities, res)
    check_claims(claim_checks, res)
    coverage = check_dataset(parts, evidence, sources, entities, res)
    repro = check_reproducibility(folder, res)

    queries = [q for rows in parts.values() for q in rows]
    src_status = [s["verification_status"] for s in sources]
    pending_sources = [s["source_id"] for s in sources if s.get("reviewer_status") != "Reviewed"]
    provisional = [q["query_id"] for q in queries
                   if any(l.get("label_status") == "PROVISIONAL" for l in q.get("relevance_labels") or [])
                   or not q.get("relevance_labels")]
    pending_queries = [q["query_id"] for q in queries if q.get("reviewer_status") != "Reviewed"]
    no_evidence = [q["query_id"] for q in queries if not q.get("expected_evidence_ids")]

    def dim(check: Optional[str], ready_if: bool, partial_if: bool) -> str:
        if check and res.blocking(check):
            return BLOCKED
        return READY if ready_if else (PARTIAL if partial_if else NOT_READY)

    schema_blocking = [f for f in res.findings if f.blocking and f.code in ("SCHEMA_FIELD_MISSING", "BAD_ENUM",
                       "BAD_ACCESS_STATUS", "BAD_VERIFICATION_STATUS", "BAD_SOURCE_TYPE", "BAD_EVIDENCE_STATUS",
                       "BAD_LABEL_STATUS")]
    all_cats = set().union(*[set(c["categories"]) for c in coverage.values()]) if coverage else set()
    dimensions = {
        "1_source_readiness": dim("A_source", all(s == "Verified" for s in src_status) and not pending_sources,
                                  any(s != "Unverified" for s in src_status)),
        "2_evidence_readiness": dim("B_traceability", False, bool(evidence)),
        "3_dataset_schema_readiness": BLOCKED if schema_blocking else READY,
        "4_query_coverage_readiness": READY if all(not c["missing_categories"] for c in coverage.values())
        else (PARTIAL if all_cats >= CATEGORIES else NOT_READY),
        "5_label_readiness": NOT_READY if provisional else READY,
        "6_independent_review_readiness": NOT_READY if (pending_sources or pending_queries) else READY,
        "7_reproducibility_readiness": BLOCKED if res.blocking("D_reproducibility") else READY,
    }
    dataset_blocking = res.blocking("C_dataset")
    if dataset_blocking:
        dimensions["3_dataset_schema_readiness"] = BLOCKED if schema_blocking else PARTIAL
    overall = (BLOCKED if res.blocking() else
               NOT_READY if NOT_READY in dimensions.values() else
               PARTIAL if PARTIAL in dimensions.values() else READY)
    return {
        "gate": "GoWell MY unified evidence-integrity and dataset-readiness gate v1",
        "dataset_folder": str(folder.name),
        "overall_status": overall,
        "dimensions": dimensions,
        "formal_experiment_authorization": "NOT AUTHORIZED (separate owner decision; this gate never authorises)",
        "data02": "NOT ACTIVATED (this gate never activates)",
        "counts": {"sources": len(sources), "sources_by_verification": _count(src_status),
                   "sources_by_access": _count(s["access_status"] for s in sources),
                   "evidence": len(evidence), "evidence_by_status": _count(e["evidence_verification_status"] for e in evidence),
                   "claim_checks": _count(c["result"] for c in claim_checks), "queries": len(queries),
                   "queries_by_partition": {p: len(r) for p, r in parts.items()},
                   "queries_by_provenance": _count(q["provenance_status"] for q in queries),
                   "queries_by_answerable": _count(q["answerable_status"] for q in queries)},
        "partition_summary": coverage,
        "reproducibility": repro,
        "blocking_findings": [asdict(f) for f in res.findings if f.blocking],
        "non_blocking_findings": [asdict(f) for f in res.findings if not f.blocking],
        "missing_evidence": {"queries_without_evidence": no_evidence,
                             "claims_not_found_or_not_checked": [
                                 {"source_id": c.get("source_id"), "entity_id": c.get("entity_id"), "claim": c["claim"],
                                  "result": c["result"]} for c in claim_checks if c["result"] in ("NOT_FOUND", "NOT_CHECKED")]},
        "pending_independent_review": {"sources": pending_sources, "queries": pending_queries,
                                       "provisional_label_queries": provisional},
        "recommended_owner_decisions": [
            "Appoint an independent reviewer for the Source Registry and evidence excerpts (all PENDING).",
            "Decide whether general (UK NHS) recovery guidance may ever enter the recovery evidence registry (P7-OD-02).",
            "Decide whether doctor information may be collected and verified (personal-data handling).",
            "Decide how to treat the broken Prince Court seed URL and the seed claims NOT FOUND on official pages.",
            "Only after review: decide whether to authorise formal RAG method experiments on RAG_DATASET_V3.",
        ],
    }


def _count(values: Iterable[Any]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for v in values:
        out[str(v)] = out.get(str(v), 0) + 1
    return dict(sorted(out.items()))


def to_markdown(r: Dict[str, Any]) -> str:
    lines = [f"# Readiness gate — {r['dataset_folder']}", "", f"**Overall: {r['overall_status']}**", "",
             f"- Formal experiments: {r['formal_experiment_authorization']}", f"- DATA-02: {r['data02']}", "",
             "| Dimension | Status |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in r["dimensions"].items()]
    lines += ["", f"Blocking findings: {len(r['blocking_findings'])}; non-blocking: {len(r['non_blocking_findings'])}"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":                                            # pragma: no cover
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    result = run_gate(a.dataset)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "readiness_gate_report.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (a.out / "readiness_gate_summary.md").write_text(to_markdown(result), encoding="utf-8")
    print(result["overall_status"], json.dumps(result["dimensions"]))
