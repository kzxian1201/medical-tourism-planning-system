"""V3 -> V4 candidate migration (GOWELLMY-ODR-20261126-R2). Offline and deterministic.

    python -m ai_service.evaluation.rag_dataset_v4.migrate_v3_to_v4 --out <new directory>

- Reads RAG_DATASET_V3 and the seed files read-only. Writes ONLY to --out, which must not exist
  yet or must be empty. V3, the seed files, the Active KB and DATA-02 are never written.
- Relationships come only from explicit fields or explicit rules. Nothing is taken from array
  position, keyword similarity or a shared entity name:
    query -> claim       V3 expected_answer_points (one query-local claim QC-<query>-NN per point)
    claim -> evidence    QC: V3 expected_evidence_ids when the pairing is unambiguous;
                         SC: the CI-07 matcher's explicit rule table
    evidence -> source   V3 evidence.source_id
    source -> rights     DATA_RIGHTS_REGISTER source_ids (per source, never a sorted list)
    claim -> contradiction  the CI-07 matcher's links
- Every V3 field that V4 does not interpret is carried verbatim under `v3_carried` (lossless).
- The one lossy step is documented and approved (design §6 step 3): evidence excerpts are not
  stored when the source's use_permitted is NONE or METADATA_ONLY. The excerpt is recoverable from
  `v3_ref` and verifiable by `excerpt_sha256`.
- Missing metadata stays null. A record that fails a record-level check is copied to
  quarantine.json and flagged, never dropped.
- The output is a CANDIDATE: approved_for_evaluation is always false.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlparse

from ai_service.evaluation.qualification import build_qualification as bq
from ai_service.evaluation.qualification import claim_matching as cm
from ai_service.evaluation.rag_dataset_v4 import schema as S
from ai_service.evaluation.rag_dataset_v4 import validator as V
from ai_service.evaluation.rag_dataset_v4 import neutralise as NZ

MIGRATION_VERSION = "v3-to-v4-migration-1.1.0"   # 1.1 (R2.1): OD-ACC-04 neutralisation; R2.1 matcher fields
ROOT = Path(__file__).resolve().parents[3]
V3_DIR = ROOT / "ai_service/evaluation/rag_dataset_v3"
SEED_FILES = ("hospitals.json", "treatments.json", "visa_rules.json", "doctors.json")
DATA_FILES = ("queries.json", "claims.json", "evidence_claim_links.json", "evidence.json", "sources.json",
              "rights.json", "contradictions.json", "quarantine.json", "field_lineage.json", "unmapped_fields.json",
              "unresolved_links.json", "validation_report.json", "content_change_register.json",
              "restricted_text_audit.json")
AUTOMATED_GET = "Automated read-only public page fetch (GET)"
CONTROL = {"Insufficient Evidence": ("CANNOT_VERIFY", "NOT_RECORDED"), "Not in KB": ("ABSTAIN_NOT_IN_KB", "KB_ABSENCE"),
           "Answerable": ("NONE", None), "Partially Answerable": ("NONE", None)}
LINEAGE = {
    "queries.query_id/query_text/partition/query_group": "V3 query fields, copied",
    "queries.entity_ids": "V3 expected_entity_ids, copied",
    "queries.evidence_ids": "V3 expected_evidence_ids, copied",
    "queries.claim_links": "one QC claim per V3 expected_answer_points entry; evidence_ids = V3 expected_evidence_ids "
                           "when the query has one answer point or one evidence id, else [] (pairing UNRESOLVED)",
    "queries.source_rights": "per evidence source: evidence.source_id -> sources.rights_id -> rights.classification",
    "queries.derived_rights": "most restrictive class in source_rights (schema.RESTRICTIVENESS); never stored independently",
    "queries.traceability_status": "rule: no evidence -> NO_EVIDENCE; pairing ambiguous -> UNRESOLVED; every chain "
                                   "resolves -> TRACEABLE; otherwise PARTIALLY_TRACEABLE",
    "queries.factual_support": "from evidence support (V3 direct/weak); NONE without evidence",
    "queries.control_type/negative_control_basis": "V3 answerable_status / ambiguity_status via migrate.CONTROL; "
                                                   "'Requires Clarification' -> CLARIFY/AMBIGUITY",
    "queries.review/approved_for_evaluation/basis_accepted_by_owner": "constant PENDING / false / false",
    "claims (SC-*)": "build_qualification.seed_claim_audit (CI-07 matcher) over the seed files",
    "claims (QC-*)": "V3 expected_answer_points",
    "evidence.provenance.source_url/publication_date/last_updated_date": "V3 source_registry, copied",
    "evidence.provenance.capture_window": "V3 manifest access_window (shared window; not a per-record time)",
    "evidence.provenance.captured_at/content_sha256": "null: not recorded in V3",
    "evidence.provenance.capture_method": "AUTOMATED_GET when the V3 verification_method states the automated GET",
    "evidence.excerpt/excerpt_storage": "V3 evidence_excerpt kept only when use_permitted allows excerpts; else NONE",
    "evidence.excerpt_sha256": "sha256 of the V3 evidence_excerpt text (UTF-8)",
    "evidence.incident_ref": "INC-01 when the source's rights record says automated access was prohibited and made",
    "evidence.validity": "V3 validity_period (all null) -> valid_from/valid_until null, validity_basis UNKNOWN",
    "sources.rights_id": "DATA_RIGHTS_REGISTER source_ids",
    "rights.use_permitted": "schema.USE_FOR_CLASS[classification]",
    "contradictions.finding": "V3-era finding; a 'SUPPORTED' row whose status is 'OPEN - naming conflict' is a CONFLICT",
    "contradictions.duplicate_of": "a CONFLICT row for the same entity+predicate as an explicit CONFLICT row",
    "*.v3_carried": "every V3 field not interpreted above, verbatim (except fields neutralised under OD-ACC-04)",
    "OD-ACC-04 neutralisation": "neutralise.apply: N1 (INC-01/PROHIBITED descriptive text withheld) and N2 (runs of >=4 tokens shared with a RESTRICTED/PROHIBITED excerpt withheld, institution names exempt); every change in content_change_register.json with previous/new sha256; residue scan in restricted_text_audit.json must be empty",
}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _dump(obj) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def _load(d: Path, name: str):
    return json.loads((d / name).read_text(encoding="utf-8"))


def _most_restrictive(classes: List[str]) -> Optional[str]:
    return min(classes, key=S.RESTRICTIVENESS.index) if classes else None


def convert(v3_dir: Path = V3_DIR) -> Dict:
    sources_v3 = _load(v3_dir, "source_registry.json")
    evidence_v3 = _load(v3_dir, "evidence_records.json")
    checks = _load(v3_dir, "claim_checks.json")
    manifest_v3 = _load(v3_dir, "manifest.json")
    queries_v3 = [q for p in S.PARTITIONS for q in _load(v3_dir, f"queries_{p}.json")]

    # -- rights and sources (per-source pairing) ------------------------------------------------
    rights = []
    for r in bq.rights_register(sources_v3):
        rights.append({**{k: r[k] for k in ("rights_id", "domain", "classification", "automated_access", "review_status",
                                              "reviewer", "review_date", "source_ids")},
                       "use_permitted": S.USE_FOR_CLASS[r["classification"]],
                       "v3_carried": {k: v for k, v in r.items() if k not in S.REQUIRED["rights"]}})
    rights_of_source = {s: r for r in rights for s in r["source_ids"]}
    sources, unmapped = [], {"sources": set(), "evidence": set(), "queries": set()}
    for s in sources_v3:
        r = rights_of_source.get(s["source_id"])
        carried = {k: v for k, v in s.items() if k not in ("source_id", "entity_id", "source_url", "access_status",
                                                           "verification_status", "publication_date", "last_updated_date")}
        unmapped["sources"] |= set(carried)
        # The V3 source registry also holds an excerpt. Same rights rule as evidence: never carried
        # as text unless the source permits excerpts; the hash keeps it verifiable from V3.
        if carried.get("evidence_excerpt") and (r or {}).get("use_permitted", "NONE") not in ("EXCERPT_WITH_ATTRIBUTION", "FULL"):
            carried["evidence_excerpt_sha256"] = _sha(carried["evidence_excerpt"].encode("utf-8"))
            carried["evidence_excerpt"] = None
        sources.append({"source_id": s["source_id"], "entity_id": s["entity_id"], "source_url": s["source_url"],
                        "rights_id": r["rights_id"] if r else None, "access_status": s["access_status"],
                        "verification_status": s["verification_status"], "publication_date": s["publication_date"],
                        "last_updated_date": s["last_updated_date"], "review": dict(S.REVIEW_PENDING),
                        "v3_ref": f"source_registry.json#{s['source_id']}", "v3_carried": carried})
    src_by_id = {s["source_id"]: s for s in sources}
    v3_src = {s["source_id"]: s for s in sources_v3}

    # -- evidence (provenance, rights-aware excerpt storage) --------------------------------------
    evidence = []
    for i, e in enumerate(evidence_v3):
        src, r = v3_src.get(e["source_id"], {}), rights_of_source.get(e["source_id"], {})
        use = r.get("use_permitted", "NONE")
        store = use in ("EXCERPT_WITH_ATTRIBUTION", "FULL")
        excerpt = e.get("evidence_excerpt")
        incident = "INC-01" if "INC-01" in str(r.get("automated_access", "")) else None
        carried = {k: v for k, v in e.items() if k not in ("evidence_id", "source_id", "entity_id", "claim", "source_location",
                                                           "evidence_excerpt", "evidence_verification_status", "support",
                                                           "validity_period", "limitations", "reviewer_status")}
        unmapped["evidence"] |= set(carried)
        evidence.append({
            "evidence_id": e["evidence_id"], "source_id": e["source_id"], "entity_id": e["entity_id"],
            "claim_text": e["claim"], "evidence_location": e.get("source_location"),
            "support": {"direct": "DIRECT", "weak": "WEAK"}.get(e.get("support"), "NONE"),
            "source_verification": e.get("evidence_verification_status") or "NONE",
            "provenance": {"source_url": src.get("source_url"), "captured_at": None,
                           "capture_window": manifest_v3.get("access_window"),
                           "capture_method": "AUTOMATED_GET" if str(src.get("verification_method", "")).startswith(AUTOMATED_GET) else None,
                           "content_sha256": None, "publication_date": src.get("publication_date"),
                           "last_updated_date": src.get("last_updated_date")},
            "excerpt_storage": "VERBATIM" if (store and excerpt) else "NONE",
            "excerpt": excerpt if store else None,
            "excerpt_sha256": _sha(excerpt.encode("utf-8")) if excerpt else None,
            "limitations": e.get("limitations"), "incident_ref": incident,
            "corpus_eligible": False,          # no rights approval and no independent review exist
            "validity": {"valid_from": None, "valid_until": None, "validity_basis": "UNKNOWN",
                         "v3_validity_period": e.get("validity_period")},
            "review": dict(S.REVIEW_PENDING), "v3_ref": f"evidence_records.json[{i}]", "v3_carried": carried})
    ev_by_id = {e["evidence_id"]: e for e in evidence}

    # -- seed claims (CI-07 matcher) and contradictions -------------------------------------------
    audit = bq.seed_claim_audit(checks, evidence_v3)
    claims, links = [], []
    for r in audit:
        claims.append({"claim_id": r["claim_id"], "claim_origin": "SEED_KB", "subject": r["subject"],
                       "predicate": r["predicate"], "value": r["value"], "disposition": r["disposition"],
                       "support": r["support"], "value_match": r["value_match"], "check_result": r["check_result"],
                       "match_status": r["match_status"], "disposition_reason": r["disposition_reason"],
                       "other_candidate_evidence_ids": [x for x in r["candidate_evidence_ids"] if x != r["evidence_id"]],
                       "validity": {"validity_status": r["validity_status"], "valid_from": None, "valid_until": None},
                       "rights_eligibility": r["rights_eligibility"],
                       "requires_human_reverification": r["requires_human_reverification"],
                       "eligibility_status": r.get("eligibility_status"), "machine_support_level": r.get("machine_support_level"),
                       "name_match": r.get("name_match"), "rejected_assertions": r.get("rejected_assertions", []),
                       "contradiction_ids": r["contradiction_ids"], "review": dict(S.REVIEW_PENDING),
                       "matcher_version": r["matcher_version"], "mapping_method": r["mapping_method"],
                       "v3_ref": f"seed:{r['subject']}:{r['predicate']}"})
        if r["evidence_id"]:
            links.append({"link_id": f"L-{r['claim_id']}-{r['evidence_id']}", "claim_id": r["claim_id"],
                          "evidence_id": r["evidence_id"], "support": r["support"], "value_match": r["value_match"],
                          "mapping_method": "RULE_TABLE", "unsupported_parts": r["unsupported_parts"]})
    contradictions = []
    for x in bq.contradictions(checks):
        conflict = cm.is_open_conflict(x)
        contradictions.append({"contradiction_id": x["contradiction_id"], "entity_id": x["entity_id"],
                               "source_id": x["source_id"], "predicate": x["predicate"],
                               "finding": "CONFLICT" if conflict else x["finding"], "v3_finding": x["finding"],
                               "status": x["status"], "detail": x["detail"],
                               "claim_ids": sorted(c["claim_id"] for c in claims if x["contradiction_id"] in c["contradiction_ids"]),
                               "duplicate_of": None})
    explicit = {(x["entity_id"], x["predicate"]): x["contradiction_id"] for x in contradictions
                if x["finding"] == "CONFLICT" and x["v3_finding"] == "CONFLICT"}
    for x in contradictions:
        if x["finding"] == "CONFLICT" and x["v3_finding"] != "CONFLICT":
            x["duplicate_of"] = explicit.get((x["entity_id"], x["predicate"]))

    # -- queries and query-local claims ------------------------------------------------------------
    queries, unresolved = [], []
    mapped_q = {"query_id", "query_text", "partition", "query_group", "expected_entity_ids", "expected_evidence_ids",
                "expected_answer_points", "answerable_status", "ambiguity_status"}
    for q in queries_v3:
        evs, points = list(q["expected_evidence_ids"]), list(q["expected_answer_points"])
        pairing_ok = len(points) <= 1 or len(evs) <= 1
        claim_links = []
        for n, text in enumerate(points, 1):
            cid = f"QC-{q['query_id']}-{n:02d}"
            claims.append({"claim_id": cid, "claim_origin": "QUERY_ANSWER_POINT", "subject": f"query:{q['query_id']}",
                           "predicate": "answer_point", "value": text, "disposition": None, "support": None,
                           "validity": {"validity_status": "NOT_ASSESSED"}, "contradiction_ids": [],
                           "review": dict(S.REVIEW_PENDING), "v3_ref": f"{q['query_id']}.expected_answer_points[{n-1}]"})
            linked = evs if pairing_ok else []
            claim_links.append({"claim_id": cid, "role": "answer_point", "evidence_ids": linked})
            for e in linked:
                links.append({"link_id": f"L-{cid}-{e}", "claim_id": cid, "evidence_id": e, "support": "AS_RECORDED_IN_V3",
                              "value_match": "NOT_APPLICABLE", "mapping_method": "V3_RECORDED", "unsupported_parts": []})
        if not pairing_ok:
            unresolved.append({"query_id": q["query_id"], "answer_points": len(points), "evidence_ids": evs,
                               "reason": "V3 does not record which evidence supports which answer point"})
        src_ids = sorted({ev_by_id[e]["source_id"] for e in evs if e in ev_by_id})
        source_rights = []
        for s in src_ids:
            r = rights_of_source.get(s)
            source_rights.append({"source_id": s, "rights_id": r["rights_id"] if r else None,
                                  "classification": r["classification"] if r else None,
                                  "use_permitted": r["use_permitted"] if r else None})
        resolved = all(e in ev_by_id and ev_by_id[e]["source_id"] in src_by_id
                       and src_by_id[ev_by_id[e]["source_id"]]["rights_id"] for e in evs)
        trace = ("NO_EVIDENCE" if not evs else "UNRESOLVED" if not pairing_ok else
                 "TRACEABLE" if resolved else "PARTIALLY_TRACEABLE")
        supports = [ev_by_id[e]["support"] for e in evs if e in ev_by_id]
        verif = [ev_by_id[e]["source_verification"] for e in evs if e in ev_by_id]
        control, basis = CONTROL[q["answerable_status"]]
        if q.get("ambiguity_status") == "Requires Clarification":
            control, basis = "CLARIFY", "AMBIGUITY"
        carried = {k: v for k, v in q.items() if k not in mapped_q}
        unmapped["queries"] |= set(carried)
        queries.append({
            "query_id": q["query_id"], "query_text": q["query_text"], "partition": q["partition"],
            "query_group": q["query_group"], "entity_ids": q["expected_entity_ids"], "evidence_ids": evs,
            "claim_links": claim_links, "source_rights": source_rights,
            "derived_rights": _most_restrictive([x["classification"] for x in source_rights if x["classification"]]),
            "corpus_eligible": False, "traceability_status": trace,
            "factual_support": "NONE" if not supports else ("WEAK" if "WEAK" in supports else "DIRECT"),
            "source_verification": "NONE" if not verif else min(verif, key=S.SOURCE_VERIFICATION.index),
            "validity_status": "UNKNOWN" if evs else "NOT_APPLICABLE",
            "control_type": control, "negative_control_basis": basis, "basis_accepted_by_owner": False,
            "v3_answerable_status": q["answerable_status"], "v3_ambiguity_status": q.get("ambiguity_status"),
            "review": dict(S.REVIEW_PENDING), "approved_for_evaluation": False,
            "v3_ref": f"queries_{q['partition']}.json#{q['query_id']}", "v3_carried": carried})

    tables = {"queries": queries, "claims": claims, "evidence_claim_links": links, "evidence": evidence,
              "sources": sources, "rights": rights, "contradictions": contradictions}
    for t, rows in tables.items():
        rows.sort(key=lambda r: r[S.ID_FIELD[t]])
    return {"tables": tables, "unresolved_links": unresolved,
            "unmapped_fields": {k: sorted(v) for k, v in unmapped.items()}}


def input_hashes(v3_dir: Path = V3_DIR) -> Dict[str, str]:
    files = {f"rag_dataset_v3/{p.name}": _sha(p.read_bytes()) for p in sorted(v3_dir.iterdir()) if p.is_file()}
    for name in SEED_FILES:
        files[f"src/data/{name}"] = _sha((bq.SEED / name).read_bytes())
    here = Path(__file__).resolve().parent
    for p in (Path(bq.__file__), Path(cm.__file__), here / "schema.py", here / "validator.py", here / "neutralise.py",
              Path(__file__)):
        files[f"code/{p.name}"] = _sha(Path(p).read_bytes())
    return files


def migrate(out: Path, v3_dir: Path = V3_DIR, generated_at: Optional[str] = None) -> Dict:
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty; candidate outputs are never overwritten")
    if out.resolve() == Path(v3_dir).resolve() or Path(v3_dir).resolve() in out.resolve().parents:
        raise ValueError("the candidate output may not be written inside RAG_DATASET_V3")
    inputs_before = input_hashes(v3_dir)
    result = convert(v3_dir)
    tables = result["tables"]
    # OD-ACC-04: neutralise INC-01 and RESTRICTED-source text in every human-readable field.
    rights_of = {s: r["classification"] for r in tables["rights"] for s in r["source_ids"]}
    ev3 = _load(v3_dir, "evidence_records.json"); src3 = _load(v3_dir, "source_registry.json")
    restricted = [e["evidence_excerpt"] for e in ev3 if rights_of.get(e["source_id"]) in ("RESTRICTED", "PROHIBITED")
                  and e.get("evidence_excerpt")]
    restricted += [s["evidence_excerpt"] for s in src3 if rights_of.get(s["source_id"]) in ("RESTRICTED", "PROHIBITED")
                   and s.get("evidence_excerpt")]
    names = [h["name"] for h in json.loads((bq.SEED / "hospitals.json").read_text(encoding="utf-8"))]
    tables, content_changes, residue = NZ.apply(tables, S.ID_FIELD, restricted, names)
    if residue:
        raise RuntimeError(f"restricted text residue after neutralisation: {residue[:5]}")
    report = V.validate(tables)
    quarantine = []
    for f in report["findings"]:
        if f["severity"] == "ERROR" and f.get("table") and f.get("record_id"):
            rec = next((r for r in tables[f["table"]] if r[S.ID_FIELD[f["table"]]] == f["record_id"]), None)
            if rec is not None:
                rec["quarantined"] = True
                quarantine.append({"table": f["table"], "record_id": f["record_id"], "check": f["check"],
                                   "detail": f["detail"]})
    out.mkdir(parents=True, exist_ok=True)
    payload = {f"{t}.json": rows for t, rows in tables.items()}
    payload.update({"quarantine.json": quarantine, "field_lineage.json": LINEAGE,
                    "unmapped_fields.json": {"carried_verbatim_under_v3_carried": result["unmapped_fields"],
                                             "lossy_transformations": ["OD-ACC-04 neutralised fields (see content_change_register.json)", "evidence.excerpt and sources.v3_carried.evidence_excerpt removed where use_permitted is "
                                                                       "NONE or METADATA_ONLY (recover from v3_ref; verify "
                                                                       "with excerpt_sha256)"]},
                    "unresolved_links.json": result["unresolved_links"], "validation_report.json": report,
                    "content_change_register.json": {"neutraliser_version": NZ.NEUTRALISER_VERSION, "changes": content_changes},
                    "restricted_text_audit.json": {"neutraliser_version": NZ.NEUTRALISER_VERSION, "shingle_tokens": NZ.SHINGLE,
                                                   "residue": residue, "exempt": ["SEED_KB claim value", "query_text",
                                                   "identifiers/URLs/hashes/enums/timestamps", "institution proper names"]}})
    outputs = {}
    for name in DATA_FILES:
        text = _dump(payload[name])
        (out / name).write_text(text, encoding="utf-8", newline="\n")
        outputs[name] = _sha(text.encode("utf-8"))
    if input_hashes(v3_dir) != inputs_before:
        raise RuntimeError("an input changed during migration")
    manifest = {
        "dataset_version": "RAG_DATASET_V4_CANDIDATE", "schema_version": S.SCHEMA_VERSION,
        "migration_version": MIGRATION_VERSION, "matcher_version": cm.MATCHER_VERSION,
        "builder_version": bq.BUILDER_VERSION, "validator_version": V.VALIDATOR_VERSION,
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "inputs": inputs_before, "outputs": outputs,
        "logical_sha256": _sha("".join(f"{k}:{outputs[k]}\n" for k in sorted(outputs)).encode()),
        "counts": {t: len(rows) for t, rows in tables.items()} | {"quarantined": len(quarantine)},
        "validation": {"errors": report["counts"]["ERROR"], "warnings": report["counts"]["WARNING"],
                       "passed": report["passed"]},
        "status": "CANDIDATE - not approved, not reviewed, not evaluation-ready; Active KB and DATA-02 untouched",
        "approved_for_evaluation": False,
    }
    (out / "manifest.json").write_text(_dump(manifest), encoding="utf-8", newline="\n")
    return manifest


if __name__ == "__main__":                                            # pragma: no cover
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    m = migrate(ap.parse_args().out)
    print(json.dumps({k: m[k] for k in ("logical_sha256", "counts", "validation", "status")}, indent=1))
