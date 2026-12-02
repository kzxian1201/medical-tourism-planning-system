"""Deterministic validator for Ground Truth v1.1.

  python -I ai_service/evaluation/engineering_completion_2026_12/gt_v1_1/validate_ground_truth_v1_1.py [--json OUT]

Re-runs the v1.0 checks G1-G6 on v1.1, then the v1.1 checks:
  V1  v1.0 file is unchanged (sha256) and v1.1 declares it as its source
  V2  every v1.0 field of every query is identical in v1.1 (ids, text, answers, chunk ids, quotes)
  V3  every relevant chunk has exactly one evidence role from the allowed set; no role for a non-relevant chunk
  V4  core groups partition relevant_chunk_ids; each group has >= 1 CORE or ALTERNATIVE member
  V5  additional_supporting_evidence chunks exist, are NOT in relevant_chunk_ids and their quotes occur verbatim
  V6  source_dimensions copy sources.csv verification_status and licence exactly, as separate fields
  V7  every query with PARTIAL relevant evidence has a query-specific limitation note (>= 60 chars, not the
      generic sources.csv note); queries without PARTIAL evidence have none
  V8  FAC-10 and TRV-06 carry their accessibility / eligibility boundaries
  V9  FRS-01..FRS-04 remain CONFLICTING_EVIDENCE with conflict_status UNRESOLVED_RETAINED
  V10 review dimensions are separate; independent human and domain review are NOT_PERFORMED; no record
      claims HUMAN_CONFIRMED or DOMAIN_APPROVED
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # ai_service/
V10_DIR = ROOT / "evaluation" / "final_eval_v1" / "dataset"
V10_GT = V10_DIR / "ground_truth.json"
V10_SHA256 = "f51ccc351d1df66e6412e0e8b1a1ae7891b929a3b67d16ac5888ef3f40f8c488"
V11_GT = HERE / "ground_truth_v1_1.json"
ROLES = {"CORE_EVIDENCE", "SUPPORTING_EVIDENCE", "ALTERNATIVE_OR_EQUIVALENT_EVIDENCE"}
GROUP_MEMBER_ROLES = {"CORE_EVIDENCE", "ALTERNATIVE_OR_EQUIVALENT_EVIDENCE"}
V10_FIELDS = ("query_id", "category", "query", "keyword_query", "expected_answer", "expected_answerability",
              "evidence_requirement", "relevant_chunk_ids", "related_chunk_ids", "evidence", "absence_checks",
              "annotation_notes")
CONFLICT_IDS = ("FRS-01", "FRS-02", "FRS-03", "FRS-04")
FORBIDDEN_CLAIMS = ("HUMAN_CONFIRMED", "DOMAIN_APPROVED", "DOMAIN_REVIEWED", "EXPERT_APPROVED")


def grouped_coverage(ranked, query: dict, k: int) -> dict:
    """Reference scoring of grouped_metric_rule: a core group is covered when a CORE or ALTERNATIVE member is
    in the top k; SUPPORTING members never count."""
    top = set(ranked[:k])
    role = {r["chunk_id"]: r["role"] for r in query["evidence_roles"]}
    groups = query["core_groups"]
    covered = sum(1 for g in groups if any(m in top and role.get(m) in GROUP_MEMBER_ROLES for m in g["members"]))
    return {"grouped_recall": covered / len(groups), "all_core_groups": 1.0 if covered == len(groups) else 0.0}


def _load_v10_checker():
    spec = importlib.util.spec_from_file_location("verify_gt_v10", V10_DIR / "verify_ground_truth.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(v11_path: Path = V11_GT):
    v10 = json.loads(V10_GT.read_text(encoding="utf-8"))
    v11 = json.loads(v11_path.read_text(encoding="utf-8"))
    with (V10_DIR / "chunks.jsonl").open(encoding="utf-8") as fh:
        chunks = {c["chunk_id"]: c for c in (json.loads(l) for l in fh)}
    with (V10_DIR / "sources.csv").open(encoding="utf-8", newline="") as fh:
        sources = {r["document_id"]: r for r in csv.DictReader(fh)}
    return v10, v11, chunks, sources


def check(v10: dict, v11: dict, chunks: dict, sources: dict, v10_sha: str | None = None) -> list[str]:
    errors: list[str] = []
    # G1-G6 (v1.0 checks) on v1.1
    errors += [f"G {e}" for e in _load_v10_checker().check(chunks, v11)]

    v10_sha = v10_sha if v10_sha is not None else _sha(V10_GT)
    if v10_sha != V10_SHA256:
        errors.append(f"V1 v1.0 hash changed: {v10_sha}")
    if v11.get("derived_from", {}).get("sha256") != V10_SHA256:
        errors.append("V1 v1.1 does not declare the v1.0 source hash")

    old = {q["query_id"]: q for q in v10["queries"]}
    new = {q["query_id"]: q for q in v11["queries"]}
    if list(old) != list(new):
        errors.append("V2 query id list/order differs from v1.0")
    generic_notes = {r["notes"].strip() for r in sources.values()}

    for qid, q in new.items():
        o = old.get(qid)
        if o is None:
            errors.append(f"V2 {qid} not in v1.0")
            continue
        for f in V10_FIELDS:
            if o.get(f) != q.get(f):
                errors.append(f"V2 {qid} field changed: {f}")
        rel = q["relevant_chunk_ids"]

        roles = q.get("evidence_roles", [])
        role_ids = [r["chunk_id"] for r in roles]
        if sorted(role_ids) != sorted(rel) or len(set(role_ids)) != len(role_ids):
            errors.append(f"V3 {qid} evidence_roles do not match relevant_chunk_ids one-to-one")
        for r in roles:
            if r.get("role") not in ROLES:
                errors.append(f"V3 {qid} invalid role {r.get('role')!r} for {r['chunk_id']}")

        groups = q.get("core_groups", [])
        members = [m for g in groups for m in g["members"]]
        if sorted(members) != sorted(rel) or len(set(members)) != len(members):
            errors.append(f"V4 {qid} core groups do not partition relevant_chunk_ids")
        role_of = {r["chunk_id"]: r for r in roles}
        for g in groups:
            if not any(role_of.get(m, {}).get("role") in GROUP_MEMBER_ROLES for m in g["members"]):
                errors.append(f"V4 {qid} group {g['group_id']} has no CORE/ALTERNATIVE member")
            for m in g["members"]:
                if role_of.get(m, {}).get("group_id") != g["group_id"]:
                    errors.append(f"V4 {qid} {m} group id mismatch")
        if q.get("grouped_metric_eligible") != (q["expected_answerability"] in {"ANSWERABLE", "CONFLICTING_EVIDENCE"}):
            errors.append(f"V4 {qid} grouped_metric_eligible inconsistent with answerability")

        for ev in q.get("additional_supporting_evidence", []):
            c = ev["chunk_id"]
            if c not in chunks:
                errors.append(f"V5 {qid} unknown extra chunk {c}")
            elif c in rel:
                errors.append(f"V5 {qid} extra support {c} is also a metric label")
            elif ev["quote"] not in chunks[c]["text"]:
                errors.append(f"V5 {qid} extra quote not in {c}")
            if ev.get("role") != "SUPPORTING_EVIDENCE":
                errors.append(f"V5 {qid} extra support must be SUPPORTING_EVIDENCE")

        dims = {d["chunk_id"]: d for d in q.get("source_dimensions", [])}
        for c in set(rel) | set(q.get("related_chunk_ids", [])):
            d = dims.get(c)
            src = sources[chunks[c]["document_id"]] if c in chunks else None
            if d is None or src is None:
                errors.append(f"V6 {qid} missing source dimensions for {c}")
                continue
            if d["source_verification_status"] != src["verification_status"]:
                errors.append(f"V6 {qid} {c} verification status re-mapped")
            if d["usage_licence"] != src["license"] or d["allowed_use"] != src["allowed_use"]:
                errors.append(f"V6 {qid} {c} usage rights re-mapped")

        partial = any(d["source_verification_status"] == "PARTIAL" and d["used_as"] == "relevant"
                      for d in dims.values())
        note = q.get("partial_source_limitation")
        if partial and (not note or len(note) < 60 or note.strip() in generic_notes):
            errors.append(f"V7 {qid} PARTIAL evidence without a specific limitation note")
        if not partial and note:
            errors.append(f"V7 {qid} limitation note on a non-PARTIAL query")

        rv = q.get("review", {})
        for k in ("ai_review", "owner_review", "independent_human_review", "domain_review_required",
                  "domain_review_status", "primary_source_verification_required"):
            if k not in rv:
                errors.append(f"V10 {qid} review dimension missing: {k}")
        if rv.get("independent_human_review") != "NOT_PERFORMED" or rv.get("domain_review_status") != "NOT_PERFORMED":
            errors.append(f"V10 {qid} claims a review that was not performed")
        if rv.get("primary_source_verification_required") != partial:
            errors.append(f"V10 {qid} primary_source_verification_required inconsistent")
        blob = json.dumps(rv)
        for bad in FORBIDDEN_CLAIMS:
            if bad in blob:
                errors.append(f"V10 {qid} forbidden review claim {bad}")

    b = {qid: " ".join(new[qid].get("answer_boundaries", [])).lower() for qid in ("FAC-10", "TRV-06") if qid in new}
    if "wheelchair" not in b.get("FAC-10", "") or "step-free" not in b.get("FAC-10", ""):
        errors.append("V8 FAC-10 accessibility boundary missing")
    if "eligib" not in b.get("TRV-06", ""):
        errors.append("V8 TRV-06 eligibility boundary missing")
    for qid in CONFLICT_IDS:
        q = new.get(qid, {})
        if q.get("expected_answerability") != "CONFLICTING_EVIDENCE" or not str(q.get("conflict_status", "")).startswith("UNRESOLVED_RETAINED"):
            errors.append(f"V9 {qid} conflict not retained")
    return errors


def summarize(v11: dict, errors: list[str], v11_path: Path = V11_GT) -> dict:
    qs = v11["queries"]
    roles = [r["role"] for q in qs for r in q["evidence_roles"]]
    return {
        "v1_0_path": "ai_service/evaluation/final_eval_v1/dataset/ground_truth.json",
        "v1_0_sha256": _sha(V10_GT), "v1_0_sha256_expected": V10_SHA256,
        "v1_1_path": "ai_service/evaluation/engineering_completion_2026_12/gt_v1_1/ground_truth_v1_1.json",
        "v1_1_sha256": _sha(v11_path),
        "n_queries": len(qs),
        "by_answerability": {a: sum(1 for q in qs if q["expected_answerability"] == a)
                             for a in sorted({q["expected_answerability"] for q in qs})},
        "role_counts": {r: roles.count(r) for r in sorted(ROLES)},
        "n_core_groups": sum(len(q["core_groups"]) for q in qs),
        "queries_with_partial_limitation": sorted(q["query_id"] for q in qs if q["partial_source_limitation"]),
        "queries_requiring_domain_review": sorted(q["query_id"] for q in qs if q["review"]["domain_review_required"]),
        "queries_requiring_primary_source_verification": sorted(
            q["query_id"] for q in qs if q["review"]["primary_source_verification_required"]),
        "conflicts_retained": sorted(q["query_id"] for q in qs if "conflict_status" in q),
        "checks": "G1-G6 + V1-V10", "errors": errors, "status": "PASS" if not errors else "FAIL",
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    v10, v11, chunks, sources = load()
    errors = check(v10, v11, chunks, sources)
    s = summarize(v11, errors)
    text = json.dumps(s, indent=1, ensure_ascii=False)
    print(text)
    if a.json:
        a.json.write_text(text + "\n", encoding="utf-8")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
