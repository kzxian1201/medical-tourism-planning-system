"""RAG data integrity and provenance checks (NED-01 preparation, 2026-11-25).

Implements the checks of 11_NED01_DATASET_QUALITY_CHECKLIST.md against the
schema of 12_RAG_SOURCE_PROVENANCE_SCHEMA.md (evidence folder
next-evaluation-phase-20261125). Deterministic, offline, read-only:

- no network: references are checked for form only; a well-formed URL is
  never treated as evidence that its page supports the data;
- the Active KB is only ever read from a temporary copy;
- nothing is upgraded: a status is computed from the evidence present, and
  a record claiming more than its evidence supports is reported, not fixed.

A dataset is evaluation-ready only when there are no blocking findings AND its
labels have been reviewed. Loading successfully proves nothing.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional
from urllib.parse import urlparse

STATUSES = ("VERIFIED", "PARTIALLY_VERIFIED", "UNVERIFIED", "OUTDATED", "CONFLICTING", "SYNTHETIC", "INCOMPLETE")
SOURCE_TYPES = ("government", "regulator", "provider_official", "professional_body", "peer_reviewed",
                "clinical_guideline", "secondary", "internal_seed", "synthetic")
LABEL_STATUSES = ("PROVISIONAL", "REVIEWED", "ADJUDICATED")
# Proposed maximum evidence age (days) before a record is OUTDATED; owner may change.
MAX_AGE_DAYS = {"price": 180, "visa": 180, "doctor": 365, "hospital": 365, "treatment": 365,
                "recovery": 730, "accommodation": 365, "default": 365}
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
BLOCKING = {"MISSING_SOURCE_ID", "MISSING_SOURCE_REF", "MALFORMED_REF", "UNKNOWN_SOURCE_ID", "DUPLICATE_RECORD",
            "DUPLICATE_QUERY", "UNSUPPORTED_FIELD", "MISSING_VERIFIED_DATE", "STATUS_INCONSISTENT",
            "SYNTHETIC_MIXED", "OUTDATED_EVIDENCE", "CONFLICTING_EVIDENCE", "BROKEN_TRACE",
            "LABEL_WITHOUT_EVIDENCE", "QUERY_WITHOUT_EXPECTED_EVIDENCE", "NOT_EXTERNAL_SOURCE",
            "VERIFIED_WITHOUT_REVIEW", "MISSING_QUERY_FIELD"}


@dataclass
class Finding:
    code: str
    item: str
    detail: str

    @property
    def blocking(self) -> bool:
        return self.code in BLOCKING


@dataclass
class Report:
    dataset: str
    kind: str                       # "corpus" | "queries" | "sources"
    counts: Dict[str, Any] = field(default_factory=dict)
    findings: List[Finding] = field(default_factory=list)
    labels_reviewed: bool = False          # query sets only
    scope: str = "real-world"              # "synthetic track only" for synthetic corpora

    def add(self, code: str, item: str, detail: str) -> None:
        self.findings.append(Finding(code, item, detail))

    @property
    def evaluation_ready(self) -> bool:
        """No blocking finding; for a query set, also reviewed labels. Loading proves nothing."""
        clean = not any(f.blocking for f in self.findings)
        return clean and self.labels_reviewed if self.kind == "queries" else clean

    def to_dict(self) -> Dict[str, Any]:
        by_code: Dict[str, int] = {}
        for f in self.findings:
            by_code[f.code] = by_code.get(f.code, 0) + 1
        return {"dataset": self.dataset, "kind": self.kind, "counts": self.counts,
                "findings_by_code": dict(sorted(by_code.items())),
                "blocking_findings": sum(f.blocking for f in self.findings),
                "labels_reviewed": self.labels_reviewed if self.kind == "queries" else None,
                "evaluation_ready": self.evaluation_ready, "scope": self.scope,
                "findings": [asdict(f) for f in self.findings]}


# ---------------------------------------------------------------------------
# References and dates
# ---------------------------------------------------------------------------

def reference_problem(ref: Any) -> Optional[str]:
    """None for a well-formed external reference, else the finding code. Form only: no
    network, and a well-formed URL is NOT evidence that its content supports anything."""
    if not isinstance(ref, str) or not ref.strip():
        return "MISSING_SOURCE_REF"
    text = ref.strip()
    if text.startswith(("doc:", "doi:", "isbn:")):
        return None if len(text) > 4 else "MALFORMED_REF"
    parsed = urlparse(text)
    if parsed.scheme in ("internal", "file", ""):
        return "NOT_EXTERNAL_SOURCE" if parsed.scheme == "internal" else "MALFORMED_REF"
    if parsed.scheme not in ("http", "https") or not parsed.netloc or " " in text or "." not in parsed.netloc:
        return "MALFORMED_REF"
    return None


def parse_day(value: Any) -> Optional[date]:
    if isinstance(value, str) and _ISO.fullmatch(value.strip()[:10]):
        try:
            return date.fromisoformat(value.strip()[:10])
        except ValueError:
            return None
    return None


# ---------------------------------------------------------------------------
# Source registry
# ---------------------------------------------------------------------------

SOURCE_REQUIRED = ("source_id", "title", "publisher", "reference", "source_type", "last_verified",
                   "jurisdiction", "supported_fields", "verification_status", "verification_method")


def check_sources(sources: List[Mapping[str, Any]], *, today: date, name: str = "sources") -> Report:
    rep = Report(name, "sources")
    seen = set()
    for s in sources:
        sid = s.get("source_id")
        item = str(sid or "<no id>")
        if not sid:
            rep.add("MISSING_SOURCE_ID", item, "source without source_id")
        elif sid in seen:
            rep.add("DUPLICATE_RECORD", item, "duplicate source_id")
        seen.add(sid)
        for key in SOURCE_REQUIRED:
            if s.get(key) in (None, "", []):
                rep.add("MISSING_SOURCE_REF" if key == "reference" else
                        "MISSING_VERIFIED_DATE" if key == "last_verified" else "INCOMPLETE_METADATA",
                        item, f"missing {key}")
        problem = reference_problem(s.get("reference"))
        if problem and s.get("reference"):
            rep.add(problem, item, "reference is not a well-formed external reference")
        status = s.get("verification_status")
        if status not in STATUSES:
            rep.add("STATUS_INCONSISTENT", item, "unknown verification_status")
        if status == "VERIFIED" and not s.get("reviewer"):
            rep.add("VERIFIED_WITHOUT_REVIEW", item, "VERIFIED with no named reviewer")
        if status == "SYNTHETIC" and s.get("source_type") != "synthetic":
            rep.add("STATUS_INCONSISTENT", item, "SYNTHETIC status but source_type is not synthetic")
        if s.get("source_type") == "synthetic" and status != "SYNTHETIC":
            rep.add("STATUS_INCONSISTENT", item, "synthetic source not labelled SYNTHETIC")
    rep.counts = {"sources": len(sources),
                  "by_status": _count(s.get("verification_status") for s in sources),
                  "by_type": _count(s.get("source_type") for s in sources)}
    return rep


# ---------------------------------------------------------------------------
# Corpus records (field-level provenance)
# ---------------------------------------------------------------------------

def check_corpus(records: List[Mapping[str, Any]], sources: Mapping[str, Mapping[str, Any]], *,
                 today: date, name: str, synthetic_corpus: bool = False) -> Report:
    """Each record: record_id, category, synthetic (bool), fields {name: value},
    field_provenance {field: [{source_id, passage}]}, verification_status, last_verified,
    transformation (optional), chunks (optional: [{chunk_id, record_id, source_id, passage}])."""
    rep = Report(name, "corpus", scope="synthetic track only" if synthetic_corpus else "real-world")
    ids, fingerprints = set(), {}
    total_fields = supported_fields = 0
    status_counts: Dict[str, int] = {}
    real = synthetic = 0
    for r in records:
        rid = str(r.get("record_id") or "<no id>")
        if not r.get("record_id"):
            rep.add("MISSING_SOURCE_ID", rid, "record without record_id")
        if rid in ids:
            rep.add("DUPLICATE_RECORD", rid, "duplicate record_id")
        ids.add(rid)
        fields = r.get("fields") or {}
        fp = hashlib.sha256(json.dumps(fields, sort_keys=True, default=str).encode()).hexdigest()
        if fields and fp in fingerprints:
            rep.add("DUPLICATE_RECORD", rid, f"same content as {fingerprints[fp]}")
        fingerprints.setdefault(fp, rid)
        is_syn = r.get("synthetic") is True
        synthetic += is_syn
        real += not is_syn
        if is_syn != synthetic_corpus:
            rep.add("SYNTHETIC_MIXED", rid, "synthetic record in a real corpus" if is_syn
                    else "real record in a synthetic corpus")
        prov = r.get("field_provenance") or {}
        supported = []
        for fname in fields:
            total_fields += 1
            evidence = prov.get(fname) or []
            usable = [e for e in evidence if e.get("source_id") in sources and e.get("passage")]
            for e in evidence:
                if e.get("source_id") not in sources:
                    rep.add("UNKNOWN_SOURCE_ID", rid, f"field {fname}: source not in registry")
                elif not e.get("passage"):
                    rep.add("BROKEN_TRACE", rid, f"field {fname}: evidence without passage reference")
            if usable:
                supported_fields += 1
                supported.append(fname)
            elif not is_syn:
                rep.add("UNSUPPORTED_FIELD", rid, f"field {fname} has no supporting evidence")
        status = r.get("verification_status")
        status_counts[str(status)] = status_counts.get(str(status), 0) + 1
        if status not in STATUSES:
            rep.add("STATUS_INCONSISTENT", rid, "missing or unknown verification_status")
        expected = _expected_status(is_syn, len(supported), len(fields))
        if status in STATUSES and _rank(status) > _rank(expected):
            rep.add("STATUS_INCONSISTENT", rid, f"status {status} claims more than the evidence supports ({expected})")
        if not is_syn:
            seen = parse_day(r.get("last_verified"))
            if seen is None:
                rep.add("MISSING_VERIFIED_DATE", rid, "no last_verified date")
            elif (today - seen).days > MAX_AGE_DAYS.get(r.get("category"), MAX_AGE_DAYS["default"]):
                rep.add("OUTDATED_EVIDENCE", rid, "last_verified older than the category's maximum age")
            if r.get("conflicts"):
                rep.add("CONFLICTING_EVIDENCE", rid, "credible sources disagree")
        for ch in r.get("chunks") or []:
            if ch.get("record_id") != r.get("record_id") or ch.get("source_id") not in sources or not ch.get("passage"):
                rep.add("BROKEN_TRACE", rid, f"chunk {ch.get('chunk_id')} can't be traced to record, source and passage")
    rep.counts = {"records": len(records), "real": real, "synthetic": synthetic,
                  "factual_fields": total_fields, "fields_with_evidence": supported_fields,
                  "fields_with_evidence_pct": round(100 * supported_fields / total_fields, 1) if total_fields else None,
                  "records_with_any_traceable_source": sum(
                      1 for r in records if any(e.get("source_id") in sources
                                                for ev in (r.get("field_provenance") or {}).values() for e in ev)),
                  "status_distribution": status_counts}
    return rep


def _expected_status(synthetic: bool, supported: int, total: int) -> str:
    if synthetic:
        return "SYNTHETIC"
    if total and supported == total:
        return "VERIFIED"
    return "PARTIALLY_VERIFIED" if supported else "UNVERIFIED"


def _rank(status: str) -> int:
    # Only for "claims more than the evidence": VERIFIED > PARTIALLY > the rest.
    return {"VERIFIED": 3, "PARTIALLY_VERIFIED": 2}.get(status, 1)


# ---------------------------------------------------------------------------
# Queries and relevance labels
# ---------------------------------------------------------------------------

QUERY_REQUIRED = ("query_id", "text", "information_need", "expected_scope", "classification", "origin",
                  "labelling_method", "label_status")


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[0-9a-z]+", (text or "").casefold()))


def check_queries(queries: List[Mapping[str, Any]], records: Mapping[str, Mapping[str, Any]],
                  sources: Mapping[str, Mapping[str, Any]], *, name: str) -> Report:
    """Each query: the QUERY_REQUIRED fields, expected (list of {record_id, source_id,
    passage, grade, rationale}), forbidden_record_ids (for not-in-KB traps)."""
    rep = Report(name, "queries")
    ids, texts = set(), {}
    reviewed = True
    for q in queries:
        qid = str(q.get("query_id") or "<no id>")
        if qid in ids:
            rep.add("DUPLICATE_QUERY", qid, "duplicate query_id")
        ids.add(qid)
        norm = _norm(q.get("text", ""))
        if norm and norm in texts:
            rep.add("DUPLICATE_QUERY", qid, f"same text as {texts[norm]}")
        texts.setdefault(norm, qid)
        for key in QUERY_REQUIRED:
            if q.get(key) in (None, "", []):
                rep.add("MISSING_QUERY_FIELD", qid, f"missing {key}")
        if q.get("label_status") not in ("REVIEWED", "ADJUDICATED"):
            reviewed = False
        expected = q.get("expected") or []
        not_in_kb = q.get("classification") == "not_in_kb"
        if not expected and not not_in_kb:
            rep.add("QUERY_WITHOUT_EXPECTED_EVIDENCE", qid, "answerable query without expected evidence")
        if not_in_kb and not q.get("forbidden_record_ids"):
            rep.add("INFO_NO_FORBIDDEN_LIST", qid, "not-in-KB query without forbidden records (trap list)")
        for e in expected:
            if e.get("record_id") not in records:
                rep.add("BROKEN_TRACE", qid, "expected record not in the corpus")
            if e.get("source_id") not in sources or not e.get("passage") or not e.get("rationale"):
                rep.add("LABEL_WITHOUT_EVIDENCE", qid, f"label for {e.get('record_id')} lacks source, passage or rationale")
    rep.labels_reviewed = reviewed and bool(queries)
    rep.counts = {"queries": len(queries), "by_classification": _count(q.get("classification") for q in queries),
                  "by_label_status": _count(q.get("label_status") for q in queries),
                  "with_expected_evidence": sum(1 for q in queries if q.get("expected"))}
    return rep


def _count(values: Iterable[Any]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for v in values:
        out[str(v)] = out.get(str(v), 0) + 1
    return dict(sorted(out.items()))


# ---------------------------------------------------------------------------
# Read-only adapters for the existing assets (never modify them)
# ---------------------------------------------------------------------------

CURATED = ("hospital", "treatment", "doctor", "visa", "accommodation", "metadata")


def active_kb_view(db_file: Path) -> List[Dict[str, Any]]:
    """The Active KB's curated records in the schema's shape, from a temporary COPY.
    Existing provenance is mapped as-is; nothing is inferred or upgraded."""
    with tempfile.TemporaryDirectory(prefix="gowell-integrity-") as tmp:
        copy = Path(tmp) / "kb.db"
        shutil.copyfile(db_file, copy)
        with closing(sqlite3.connect(f"{copy.as_uri()}?mode=ro", uri=True)) as con:
            rows = con.execute("SELECT entity_id, category, full_json, last_updated FROM knowledge_entities "
                               f"WHERE category IN ({','.join('?' * len(CURATED))})", CURATED).fetchall()
    out = []
    for eid, cat, fj, last in rows:
        d = json.loads(fj)
        prov = d.get("provenance") or {}
        data = d.get("data") if isinstance(d.get("data"), dict) else {}
        status = prov.get("verification_status")
        out.append({"record_id": eid, "category": cat, "synthetic": bool(prov.get("is_mock_data")),
                    "fields": data, "field_provenance": {},          # the KB stores no field-level evidence
                    "verification_status": status.upper() if isinstance(status, str) else None,
                    "last_verified": None,                          # record dates are not verification dates
                    "record_source": prov.get("source"), "record_source_ref": prov.get("source_url")})
    return out


def kb_lookup_cases_view(path: Path) -> List[Dict[str, Any]]:
    """kb_lookup_cases.json in the query schema's shape (fields it lacks stay missing)."""
    spec = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for c in spec["cases"]:
        # Answerable cases list gold ids in "expected"; ambiguous cases in "acceptable" (grade 1).
        expected = [{"record_id": rid, "source_id": None, "passage": None, "grade": 2, "rationale": None}
                    for rid in (c.get("expected") or [])]
        expected += [{"record_id": rid, "source_id": None, "passage": None, "grade": 1, "rationale": None}
                     for rid in (c.get("acceptable") or [])]
        out.append({"query_id": c["id"], "text": c.get("query"), "information_need": None, "expected_scope": None,
                    "classification": c.get("type"), "origin": "developer-written (single author)",
                    "labelling_method": None, "label_status": "PROVISIONAL", "expected": expected,
                    "forbidden_record_ids": [], "acceptable": c.get("acceptable")})
    return out


def assess_existing_assets(repo: Path, *, today: date) -> Dict[str, Any]:
    """Data-quality report for the assets that exist today (read-only)."""
    kb = active_kb_view(repo / "ai_service/src/db/medical_knowledge.db")
    registry: Dict[str, Dict[str, Any]] = {}                        # no source registry exists yet
    corpus = check_corpus(kb, registry, today=today, name="Active KB (curated categories, copy)")
    for r in kb:
        problem = reference_problem(r["record_source_ref"])
        if problem:
            corpus.add(problem, r["record_id"], "record-level source is not an external reference")
    corpus.counts["record_sources"] = _count(r["record_source"] for r in kb)
    corpus.counts["by_category"] = _count(r["category"] for r in kb)
    queries = check_queries(kb_lookup_cases_view(repo / "ai_service/evaluation/kb_lookup_cases.json"),
                            {r["record_id"]: r for r in kb}, registry, name="kb_lookup_cases.json (30)")
    syn_path = repo / "ai_service/evaluation/rag_method_v2/corpus_v2.json"
    syn = json.loads(syn_path.read_text(encoding="utf-8"))
    syn_records = [{"record_id": r.get("entity_id") or r.get("id"), "category": r.get("category"),
                    "synthetic": bool(syn.get("synthetic")), "fields": r.get("data") or r.get("fields") or {},
                    "field_provenance": {}, "verification_status": "SYNTHETIC" if syn.get("synthetic") else None}
                   for r in syn.get("records", [])]
    synthetic = check_corpus(syn_records, registry, today=today, name="rag_method_v2 corpus (synthetic)",
                             synthetic_corpus=True)
    recovery = json.loads((repo / "ai_service/src/data/recovery_evidence.json").read_text(encoding="utf-8"))
    return {"assessed_on": today.isoformat(),
            "active_kb_sha256": hashlib.sha256((repo / "ai_service/src/db/medical_knowledge.db").read_bytes()).hexdigest(),
            "reports": [corpus.to_dict(), queries.to_dict(), synthetic.to_dict()],
            "source_registry": {"exists": False, "sources": 0},
            "recovery_evidence_registry": {"entries": len(recovery.get("entries", []))}}


if __name__ == "__main__":                                            # pragma: no cover
    import argparse
    parser = argparse.ArgumentParser(description="Read-only RAG data integrity report")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = assess_existing_assets(args.repo, today=date.today())
    args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    for rep in result["reports"]:
        print(rep["dataset"], "| ready:", rep["evaluation_ready"], "| blocking:", rep["blocking_findings"],
              "|", rep["counts"])
