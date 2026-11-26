"""RAG_DATASET_V4 validator: the 20 checks required by GOWELLMY-MASTER-EXEC-R2 §3.5.

Severity: ERROR (invalid; the record is quarantined), WARNING (valid but incomplete, e.g. missing
provenance that is honestly null), INFO.

`passed` means "no ERROR". It NEVER means approved, reviewed or evaluation-ready:
approved_for_evaluation is always false here.

Traceability is checked separately from factual support. A fully traceable chain whose evidence
does not support the answer is still TRACEABLE.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional

from ai_service.evaluation.rag_dataset_v4 import schema as S

VALIDATOR_VERSION = "rag-dataset-v4-validator-1.0.0"
CHECKS = {1: "schema validity", 2: "unique identifiers", 3: "relationship integrity", 4: "query-to-claim integrity",
          5: "claim-to-evidence integrity", 6: "evidence-to-source integrity", 7: "source-to-rights integrity",
          8: "rights eligibility", 9: "provenance completeness", 10: "validity metadata", 11: "reviewer metadata",
          12: "contradiction mapping", 13: "partition integrity", 14: "duplicate query detection",
          15: "group leakage", 16: "evidence leakage", 17: "negative control semantics", 18: "missing evidence",
          19: "unsupported disposition", 20: "candidate manifest integrity"}


class _R:
    def __init__(self):
        self.findings: List[Dict] = []

    def add(self, n, severity, detail, table=None, record_id=None):
        self.findings.append({"check_no": n, "check": CHECKS[n], "severity": severity, "table": table,
                              "record_id": record_id, "detail": detail})


def _norm(t: str) -> str:
    return " ".join(re.findall(r"[0-9a-z]+", (t or "").lower()))


def validate(tables: Dict[str, List[Dict]], out_dir: Optional[Path] = None) -> Dict:
    r = _R()
    ids: Dict[str, Dict[str, Dict]] = {}
    # 1 schema and 2 unique ids
    for t in S.TABLES:
        rows = tables.get(t)
        if rows is None:
            r.add(1, "ERROR", f"table '{t}' missing")
            continue
        idf = S.ID_FIELD[t]
        counts = Counter(row.get(idf) for row in rows)
        for k, n in counts.items():
            if n > 1:
                r.add(2, "ERROR", f"{idf} '{k}' appears {n} times", t, k)
        ids[t] = {row.get(idf): row for row in rows}
        for row in rows:
            rid = row.get(idf)
            for f in S.REQUIRED[t]:
                if f not in row:
                    r.add(1, "ERROR", f"required field '{f}' missing", t, rid)
                elif row[f] is None and f not in S.NULLABLE:
                    r.add(1, "ERROR", f"required field '{f}' is null", t, rid)
            for (tt, f), allowed in S.ENUMS.items():
                if tt == t and f in row and row[f] not in allowed:
                    r.add(1, "ERROR", f"'{f}'={row[f]!r} not in the closed vocabulary", t, rid)
            # conditional nulls (schema.NULLABLE comments)
            if t == "claims" and row.get("claim_origin") == "SEED_KB" and row.get("disposition") is None:
                r.add(1, "ERROR", "seed claim without a disposition", t, rid)
            if t == "queries" and (row.get("derived_rights") is None) != (not row.get("evidence_ids")):
                r.add(1, "ERROR", "derived_rights may be null only when the query has no evidence", t, rid)
    if any(t not in ids for t in S.TABLES):
        return _result(r)
    if any(f["check_no"] == 1 and "missing" in f["detail"] for f in r.findings):
        # Relational checks assume every required field exists; on malformed input they are not
        # run (reported, never silently passed).
        r.add(1, "ERROR", "relational checks 3-20 NOT RUN: required fields missing (fix schema errors first)")
        return _result(r)
    Q, C, L, E, SRC, RR, X = (ids[t] for t in S.TABLES)

    # 3 relationship integrity (all references resolve) + 5 claim->evidence + 6 evidence->source
    for lid, l in L.items():
        if l["claim_id"] not in C:
            r.add(3, "ERROR", f"link references unknown claim {l['claim_id']}", "evidence_claim_links", lid)
        if l["evidence_id"] not in E:
            r.add(3, "ERROR", f"link references unknown evidence {l['evidence_id']}", "evidence_claim_links", lid)
        c, e = C.get(l["claim_id"]), E.get(l["evidence_id"])
        if c and e and c["claim_origin"] == "SEED_KB" and c["subject"] != e["entity_id"]:
            r.add(5, "ERROR", f"claim subject {c['subject']} != evidence entity {e['entity_id']}", "evidence_claim_links", lid)
        if c and c["claim_origin"] == "SEED_KB" and l["mapping_method"] == "V3_RECORDED":
            r.add(5, "ERROR", "seed claims need an explicit rule or human mapping", "evidence_claim_links", lid)
    for eid, e in E.items():
        if e["source_id"] not in SRC:
            r.add(6, "ERROR", f"evidence source {e['source_id']} not in sources", "evidence", eid)
        elif SRC[e["source_id"]]["entity_id"] != e["entity_id"]:
            r.add(6, "ERROR", "evidence entity differs from its source's entity", "evidence", eid)
        elif e["provenance"].get("source_url") != SRC[e["source_id"]]["source_url"]:
            r.add(6, "ERROR", "provenance source_url differs from the source registry", "evidence", eid)
    # 7 source -> rights
    rights_members = defaultdict(list)
    for rid, x in RR.items():
        for s in x["source_ids"]:
            rights_members[s].append(rid)
        if x["use_permitted"] != S.USE_FOR_CLASS.get(x["classification"]):
            r.add(7, "ERROR", f"use_permitted {x['use_permitted']} inconsistent with {x['classification']}", "rights", rid)
    for sid, s in SRC.items():
        if s["rights_id"] not in RR:
            r.add(7, "ERROR", f"rights_id {s['rights_id']} unknown", "sources", sid)
        elif rights_members.get(sid) != [s["rights_id"]]:
            r.add(7, "ERROR", f"source listed under rights {rights_members.get(sid)}", "sources", sid)
    # 4 query->claim, 8 rights eligibility (query level), 13 partition, 17 negative controls, 18 missing evidence
    for qid, q in Q.items():
        if q["approved_for_evaluation"] is not False:
            r.add(8, "ERROR", "approved_for_evaluation must be false for a candidate", "queries", qid)
        for cl in q["claim_links"]:
            c = C.get(cl.get("claim_id"))
            if c is None:
                r.add(4, "ERROR", f"claim link to unknown claim {cl.get('claim_id')}", "queries", qid)
                continue
            if cl.get("role") not in S.CLAIM_ROLES:
                r.add(1, "ERROR", f"claim role {cl.get('role')!r} invalid", "queries", qid)
            for e in cl.get("evidence_ids", []):
                if e not in q["evidence_ids"]:
                    r.add(4, "ERROR", f"claim link evidence {e} not among the query's evidence", "queries", qid)
                if f"L-{cl['claim_id']}-{e}" not in L:
                    r.add(4, "ERROR", f"no evidence_claim_link for {cl['claim_id']} -> {e}", "queries", qid)
        for e in q["evidence_ids"]:
            if e not in E:
                r.add(3, "ERROR", f"query evidence {e} unknown", "queries", qid)
        expected_src = sorted({E[e]["source_id"] for e in q["evidence_ids"] if e in E})
        given = [x.get("source_id") for x in q["source_rights"]]
        if sorted(given) != expected_src:
            r.add(8, "ERROR", f"source_rights {given} != sources of its evidence {expected_src}", "queries", qid)
        for x in q["source_rights"]:
            s = SRC.get(x.get("source_id"))
            if s and (x.get("rights_id") != s["rights_id"] or x.get("classification") != RR.get(s["rights_id"], {}).get("classification")):
                r.add(8, "ERROR", f"per-source rights for {x.get('source_id')} disagree with the rights register", "queries", qid)
        classes = [x["classification"] for x in q["source_rights"] if x.get("classification")]
        derived = min(classes, key=S.RESTRICTIVENESS.index) if classes else None
        if q["derived_rights"] != derived:
            r.add(8, "ERROR", f"derived_rights {q['derived_rights']} != most restrictive {derived}", "queries", qid)
        if q["corpus_eligible"] and (derived in ("PROHIBITED", "RESTRICTED") or any(not E[e]["corpus_eligible"] for e in q["evidence_ids"] if e in E)):
            r.add(8, "ERROR", "query marked corpus_eligible with an ineligible source", "queries", qid)
        if q["partition"] not in S.PARTITIONS:
            r.add(13, "ERROR", "invalid partition", "queries", qid)
        has_ev = bool(q["evidence_ids"])
        if (q["traceability_status"] == "NO_EVIDENCE") != (not has_ev):
            r.add(17, "ERROR", "NO_EVIDENCE must be used exactly when the query has no evidence", "queries", qid)
        if q["control_type"] == "NONE" and not has_ev:
            r.add(17, "ERROR", "a positive query (control_type NONE) needs evidence", "queries", qid)
        if q["control_type"] != "NONE" and q["negative_control_basis"] is None:
            r.add(17, "ERROR", "a negative control needs a basis (NOT_RECORDED if unknown)", "queries", qid)
        if q["negative_control_basis"] == "CONFIRMED_ABSENT" and not (has_ev and q["review"].get("independent")):
            r.add(17, "ERROR", "CONFIRMED_ABSENT needs evidence and an independent review", "queries", qid)
        if q["basis_accepted_by_owner"] and q["negative_control_basis"] in ("NOT_FOUND_ON_SOURCES_READ", "NOT_CHECKED", "NOT_RECORDED"):
            r.add(17, "WARNING", "owner accepted a control resting on NOT_FOUND / NOT_CHECKED", "queries", qid)
        if q["control_type"] != "NONE" and q["negative_control_basis"] in ("NOT_RECORDED", "NOT_FOUND_ON_SOURCES_READ", "NOT_CHECKED") \
                and not q["basis_accepted_by_owner"]:
            r.add(17, "WARNING", f"negative-control basis {q['negative_control_basis']} not accepted by the owner", "queries", qid)
        if q["control_type"] == "NONE" and not q["claim_links"]:
            r.add(18, "ERROR", "positive query without answer claims", "queries", qid)
        for cl in q["claim_links"]:
            if cl.get("role") == "answer_point" and not cl.get("evidence_ids") and has_ev:
                r.add(18, "WARNING", f"{cl['claim_id']} has no paired evidence (pairing unresolved)", "queries", qid)
        if q["traceability_status"] == "TRACEABLE" and q["factual_support"] in ("WEAK", "CONTRADICTS"):
            r.add(19, "INFO", "traceable but the evidence is weak: traceability is not correctness", "queries", qid)
    # 8 rights eligibility (evidence level)
    for eid, e in E.items():
        s = SRC.get(e["source_id"])
        x = RR.get(s["rights_id"]) if s else None
        use = x["use_permitted"] if x else "NONE"
        if use in ("NONE", "METADATA_ONLY") and (e["excerpt_storage"] != "NONE" or e.get("excerpt")):
            r.add(8, "ERROR", f"excerpt stored although use_permitted is {use}", "evidence", eid)
        if e["corpus_eligible"] and (use != "FULL" or e["incident_ref"] or e["review"].get("status") != "ACCEPTED"):
            r.add(8, "ERROR", "evidence corpus_eligible without approved rights, clean provenance and review", "evidence", eid)
        if x and x["classification"] == "PROHIBITED" and e["provenance"].get("capture_method") == "AUTOMATED_GET" and not e["incident_ref"]:
            r.add(8, "ERROR", "automated capture from a PROHIBITED publisher without an incident record", "evidence", eid)
    # 9 provenance completeness (honest nulls are warnings, never filled)
    missing = Counter()
    for eid, e in E.items():
        for f in ("captured_at", "content_sha256", "publication_date", "last_updated_date", "capture_method"):
            if e["provenance"].get(f) is None:
                missing[f] += 1
    for f, n in sorted(missing.items()):
        r.add(9, "WARNING", f"provenance.{f} unknown for {n}/{len(E)} evidence records (left null)", "evidence")
    # 10 validity, 19 unsupported disposition (seed claims)
    for cid, c in C.items():
        if c["claim_origin"] != "SEED_KB":
            continue
        d = c["disposition"]
        v = c.get("validity", {})
        if c["predicate"] == "certification" and d == "CONFIRMED" and not (v.get("valid_until") or v.get("validity_status") == "KNOWN"):
            r.add(10, "ERROR", "certification CONFIRMED without current-validity evidence", "claims", cid)
        claim_links = [l for l in L.values() if l["claim_id"] == cid]
        if d == "CONFIRMED" and not any(l["support"] == "DIRECT" and l["value_match"] in ("EXACT", "ENTAILED") for l in claim_links):
            r.add(19, "ERROR", "CONFIRMED without a DIRECT, value-matching evidence link", "claims", cid)
        if d in ("NOT_FOUND", "NOT_CHECKED") and claim_links:
            r.add(19, "ERROR", f"{d} claim has an evidence link", "claims", cid)
        if d == "CONFIRMED_ABSENT":
            r.add(19, "ERROR", "CONFIRMED_ABSENT needs explicit evidence of absence (none exists in V3)", "claims", cid)
        if any(l["value_match"] == "DIFFERENT" for l in claim_links) and d not in ("CONFLICT",):
            r.add(19, "ERROR", "evidence states a different value but the claim is not a CONFLICT", "claims", cid)
    # 11 reviewer metadata
    for t in ("queries", "claims", "evidence", "sources"):
        for rid, row in ids[t].items():
            rv = row.get("review") or {}
            if rv.get("status") not in S.REVIEW_STATUS:
                r.add(11, "ERROR", f"review status {rv.get('status')!r} invalid", t, rid)
            if rv.get("status") == "ACCEPTED" and not rv.get("independent"):
                r.add(11, "ERROR", "ACCEPTED without an independent reviewer", t, rid)
            if rv.get("independent") and not (rv.get("reviewer_id") and rv.get("reviewed_at")):
                r.add(11, "ERROR", "independent review without reviewer identity and time", t, rid)
    # 12 contradiction mapping
    for xid, x in X.items():
        for cid in x["claim_ids"]:
            if cid not in C:
                r.add(12, "ERROR", f"contradiction references unknown claim {cid}", "contradictions", xid)
            elif xid not in C[cid]["contradiction_ids"]:
                r.add(12, "ERROR", f"claim {cid} does not link back", "contradictions", xid)
            elif x["finding"] == "CONFLICT" and str(x["status"]).startswith("OPEN") and C[cid]["disposition"] == "CONFIRMED":
                r.add(12, "ERROR", f"claim {cid} CONFIRMED despite open CONFLICT", "contradictions", xid)
        if x["duplicate_of"] and x["duplicate_of"] not in X:
            r.add(12, "ERROR", "duplicate_of references an unknown contradiction", "contradictions", xid)
    for cid, c in C.items():
        for xid in c["contradiction_ids"]:
            if xid not in X:
                r.add(12, "ERROR", f"claim links unknown contradiction {xid}", "claims", cid)
    # 14 duplicates, 15 group leakage, 16 evidence leakage, 13 entity overlap (reported, not rejected)
    texts = defaultdict(list)
    groups, evp, entp = defaultdict(set), defaultdict(set), defaultdict(set)
    for qid, q in Q.items():
        texts[_norm(q["query_text"])].append(qid)
        groups[q["query_group"]].add(q["partition"])
        for e in q["evidence_ids"]:
            evp[e].add(q["partition"])
        for e in q["entity_ids"]:
            entp[e].add(q["partition"])
    for t, qs in texts.items():
        if len(qs) > 1:
            for qid in qs[1:]:
                r.add(14, "ERROR", f"duplicate query text (also {qs[0]})", "queries", qid)
    for g, p in groups.items():
        if len(p) > 1:
            r.add(15, "ERROR", f"group {g} spans partitions {sorted(p)}", "queries")
    for e, p in evp.items():
        if len(p) > 1:
            r.add(16, "ERROR", f"evidence {e} used in partitions {sorted(p)}", "queries")
    overlap = {e: sorted(p) for e, p in entp.items() if len(p) > 1}
    if overlap:
        r.add(13, "INFO", f"{len(overlap)} entities appear in more than one partition (reported for review; "
                          f"entity reuse is not by itself leakage): {overlap}")
    # 20 manifest integrity
    if out_dir is not None:
        for f in verify_manifest(Path(out_dir)):
            r.add(20, "ERROR", f)
    return _result(r)


def verify_manifest(out_dir: Path) -> List[str]:
    """Problems with a written candidate's manifest (empty list = consistent)."""
    problems = []
    mpath = out_dir / "manifest.json"
    if not mpath.exists():
        return ["manifest.json missing"]
    m = json.loads(mpath.read_text(encoding="utf-8"))
    for name, h in m.get("outputs", {}).items():
        p = out_dir / name
        if not p.exists():
            problems.append(f"{name} listed in the manifest but missing")
        elif hashlib.sha256(p.read_bytes()).hexdigest() != h:
            problems.append(f"{name} hash differs from the manifest")
    extra = {p.name for p in out_dir.iterdir() if p.is_file()} - set(m.get("outputs", {})) - {"manifest.json"}
    if extra:
        problems.append(f"files not in the manifest: {sorted(extra)}")
    logical = hashlib.sha256("".join(f"{k}:{v}\n" for k, v in sorted(m.get("outputs", {}).items())).encode()).hexdigest()
    if logical != m.get("logical_sha256"):
        problems.append("logical_sha256 does not match the listed outputs")
    if m.get("approved_for_evaluation") is not False:
        problems.append("a candidate manifest must say approved_for_evaluation: false")
    return problems


def _result(r: _R) -> Dict:
    counts = Counter(f["severity"] for f in r.findings)
    by_check = {n: Counter(f["severity"] for f in r.findings if f["check_no"] == n) for n in CHECKS}
    return {"validator_version": VALIDATOR_VERSION, "passed": counts["ERROR"] == 0,
            "approved_for_evaluation": False,
            "meaning": "passed = no ERROR finding; it does not mean approved, reviewed or evaluation-ready",
            "counts": {k: counts.get(k, 0) for k in ("ERROR", "WARNING", "INFO")},
            "checks": {f"{n:02d} {CHECKS[n]}": dict(by_check[n]) or {"OK": 1} for n in CHECKS},
            "findings": sorted(r.findings, key=lambda f: (f["check_no"], f["severity"], str(f["table"]), str(f["record_id"]), f["detail"]))}
