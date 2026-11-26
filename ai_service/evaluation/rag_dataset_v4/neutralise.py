"""R2.1 (OD-ACC-04): neutralise INC-01-derived and RESTRICTED-source text in a V4 candidate.

Two rules. Every change is recorded with the previous and new sha256 of the field; the withheld
text itself is never written anywhere in the output.

N1  INC-01 / PROHIBITED sources: every descriptive field derived from those pages is withheld,
    verbatim or not (evidence text, carried source descriptions, contradiction details, answer
    labels and reviewer notes of queries whose evidence is only INC-01, and the limitation text
    quoted in claim reasons). Process metadata (dates, method, IDs, hashes, incident refs) is kept.
N2  RESTRICTED sources: in every human-readable field, each run of >= SHINGLE consecutive
    normalised tokens shared with a RESTRICTED/PROHIBITED excerpt is withheld. A run is exempt only
    when it lies entirely inside an institution's proper name (seed hospital names, accrediting
    bodies), which is factual metadata, not expression.

Exempt fields: seed-derived claim values (SEED_KB `value`, from src/data/hospitals.json, which
predates the 2026-11-25 reads), user query text (`query_text`), and identifiers, URLs, hashes,
enums and timestamps.
"""
from __future__ import annotations

import hashlib
import re
from typing import Dict, Iterable, List, Sequence, Set, Tuple

NEUTRALISER_VERSION = "v4-neutraliser-1.0.0"
SHINGLE = 4
N1_MARK = "[withheld: INC-01 / PROHIBITED source content; see the restricted historical V3 record]"
N2_MARK = "[restricted excerpt withheld]"
ACCREDITOR_NAMES = ("joint commission international jci", "joint commission international",
                    "australian council on healthcare standards achs", "australian council on healthcare standards",
                    "malaysian society for quality in health", "malaysia healthcare travel council")
SKIP_KEYS = {"evidence_id", "source_id", "claim_id", "query_id", "link_id", "rights_id", "contradiction_id", "source_url",
             "excerpt_sha256", "evidence_excerpt_sha256", "v3_ref", "partition", "query_group", "entity_id", "entity_ids",
             "subject", "domain", "terms_url", "capture_window", "matcher_version", "mapping_method", "classification",
             "use_permitted", "incident_ref", "evidence_ids", "source_ids", "claim_ids", "contradiction_ids", "duplicate_of",
             "accessed_at", "captured_at", "publication_date", "last_updated_date", "created_at", "query_text"}
N1_SOURCE_FIELDS = ("source_name", "source_owner", "relevant_claims", "evidence_location", "limitations")
N1_EVIDENCE_FIELDS = ("claim_text", "limitations", "evidence_location")
_TOK = re.compile(r"[0-9A-Za-z]+")


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _tok(s: str) -> List[str]:
    return [m.group(0).lower() for m in _TOK.finditer(s or "")]


def _contains(hay: Sequence[str], needle: Sequence[str]) -> bool:
    n = len(needle)
    return any(list(hay[i:i + n]) == list(needle) for i in range(len(hay) - n + 1))


class Neutraliser:
    def __init__(self, restricted_texts: Iterable[str], proper_names: Iterable[str]):
        self.shingles: Set[Tuple[str, ...]] = set()
        for t in restricted_texts:
            tk = _tok(t)
            for i in range(len(tk) - SHINGLE + 1):
                self.shingles.add(tuple(tk[i:i + SHINGLE]))
        self.names = [_tok(n) for n in list(proper_names) + list(ACCREDITOR_NAMES) if n]
        self.changes: List[Dict] = []

    def _exempt(self, sh: Tuple[str, ...]) -> bool:
        return any(_contains(n, sh) for n in self.names)

    def restricted_spans(self, text: str) -> List[Tuple[int, int]]:
        toks = list(_TOK.finditer(text or ""))
        low = [m.group(0).lower() for m in toks]
        covered = [False] * len(low)
        for i in range(len(low) - SHINGLE + 1):
            sh = tuple(low[i:i + SHINGLE])
            if sh in self.shingles and not self._exempt(sh):
                for j in range(i, i + SHINGLE):
                    covered[j] = True
        spans, i = [], 0
        while i < len(low):
            if covered[i]:
                j = i
                while j + 1 < len(low) and covered[j + 1]:
                    j += 1
                spans.append((toks[i].start(), toks[j].end()))
                i = j + 1
            else:
                i += 1
        return spans

    def _record(self, table, rid, path, rule, old, new, note):
        self.changes.append({"table": table, "record_id": rid, "field": path, "rule": rule,
                             "previous_sha256": _sha(old), "new_sha256": _sha(new), "note": note})

    def withhold(self, table, rid, path, old, note):
        """N1: replace the whole field."""
        if not isinstance(old, str) or not old or old == N1_MARK:
            return old
        self._record(table, rid, path, "N1", old, N1_MARK, note)
        return N1_MARK

    def scrub(self, obj, table, rid, path=""):
        """N2: recursively replace restricted runs in every non-exempt string."""
        if isinstance(obj, dict):
            return {k: (v if k in SKIP_KEYS else self.scrub(v, table, rid, f"{path}.{k}")) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.scrub(v, table, rid, f"{path}[{i}]") for i, v in enumerate(obj)]
        if isinstance(obj, str) and obj not in (N1_MARK,):
            spans = self.restricted_spans(obj)
            if spans:
                new, last = [], 0
                for a, b in spans:
                    new.append(obj[last:a]); new.append(N2_MARK); last = b
                new.append(obj[last:])
                out = "".join(new)
                self._record(table, rid, path, "N2", obj, out, f"{len(spans)} restricted run(s) withheld")
                return out
        return obj

    def residue(self, tables: Dict[str, List[Dict]], id_field: Dict[str, str], seed_value_exempt=True) -> List[Dict]:
        """Every remaining restricted run in non-exempt fields (must be empty after neutralising)."""
        found = []

        def walk(o, t, rid, path):
            if isinstance(o, dict):
                for k, v in o.items():
                    if k in SKIP_KEYS or (seed_value_exempt and t == "claims" and k == "value" and rid.startswith("SC-")):
                        continue
                    walk(v, t, rid, f"{path}.{k}")
            elif isinstance(o, list):
                for i, v in enumerate(o):
                    walk(v, t, rid, f"{path}[{i}]")
            elif isinstance(o, str) and self.restricted_spans(o):
                found.append({"table": t, "record_id": rid, "field": path})
        for t, rows in tables.items():
            for r in rows:
                walk(r, t, r[id_field[t]], "")
        return found


def apply(tables: Dict[str, List[Dict]], id_field: Dict[str, str], restricted_texts: Iterable[str],
          proper_names: Iterable[str]) -> Tuple[Dict[str, List[Dict]], List[Dict], List[Dict]]:
    nz = Neutraliser(restricted_texts, proper_names)
    rights = {s: r for r in tables["rights"] for s in r["source_ids"]}
    prohibited = {s for s, r in rights.items() if r["classification"] == "PROHIBITED"}
    inc_ev = {e["evidence_id"] for e in tables["evidence"] if e.get("incident_ref") or e["source_id"] in prohibited}

    # ---- N1 ----------------------------------------------------------------------------------
    for e in tables["evidence"]:
        if e["evidence_id"] in inc_ev:
            for f in N1_EVIDENCE_FIELDS:
                e[f] = nz.withhold("evidence", e["evidence_id"], f".{f}", e.get(f), "INC-01 evidence description")
            e["content_withheld"] = True
    for s in tables["sources"]:
        if s["source_id"] in prohibited:
            for f in N1_SOURCE_FIELDS:
                v = s["v3_carried"].get(f)
                if isinstance(v, list):
                    s["v3_carried"][f] = [nz.withhold("sources", s["source_id"], f".v3_carried.{f}[{i}]", x, "INC-01 page description")
                                          for i, x in enumerate(v)]
                else:
                    s["v3_carried"][f] = nz.withhold("sources", s["source_id"], f".v3_carried.{f}", v, "INC-01 page description")
            s["content_withheld"] = True
    for x in tables["contradictions"]:
        if x["source_id"] in prohibited and re.search(r"EV-[A-Z]+-", x.get("detail") or "") and \
                any(ev in (x.get("detail") or "") for ev in inc_ev):
            x["detail"] = nz.withhold("contradictions", x["contradiction_id"], ".detail", x["detail"],
                                      "detail derived from INC-01 evidence")
            x["content_withheld"] = True
    inc_only_q = {q["query_id"] for q in tables["queries"] if q["evidence_ids"] and set(q["evidence_ids"]) <= inc_ev}
    for c in tables["claims"]:
        if c["claim_origin"] == "QUERY_ANSWER_POINT" and any(c["claim_id"].startswith(f"QC-{q}-") for q in inc_only_q):
            c["value"] = nz.withhold("claims", c["claim_id"], ".value", c["value"], "answer label grounded only in INC-01 evidence")
            c["content_withheld"] = True
    for q in tables["queries"]:
        if q["query_id"] in inc_only_q:
            q["v3_carried"]["reviewer_notes"] = nz.withhold("queries", q["query_id"], ".v3_carried.reviewer_notes",
                                                            q["v3_carried"].get("reviewer_notes"), "note describes INC-01 page content")
            q["content_withheld"] = True
    links_by_claim = {}
    for l in tables["evidence_claim_links"]:
        links_by_claim.setdefault(l["claim_id"], []).append(l["evidence_id"])
    for c in tables["claims"]:
        if c["claim_origin"] == "SEED_KB" and set(links_by_claim.get(c["claim_id"], [])) & inc_ev and c.get("disposition_reason"):
            parts = [p for p in c["disposition_reason"].split("; ") if not p.startswith("limitation:")]
            new = "; ".join(parts + ["limitation text withheld (INC-01)"])
            if new != c["disposition_reason"]:
                nz._record("claims", c["claim_id"], ".disposition_reason", "N1", c["disposition_reason"], new,
                           "INC-01 limitation text removed from the reason")
                c["disposition_reason"] = new

    # ---- N2 ----------------------------------------------------------------------------------
    for t, rows in tables.items():
        idf = id_field[t]
        for i, r in enumerate(rows):
            keep = r.get("value") if (t == "claims" and r.get("claim_origin") == "SEED_KB") else None
            new = nz.scrub(r, t, r[idf])
            if keep is not None:
                new["value"] = keep                         # seed value exempt (pre-existing seed data)
                nz.changes = [ch for ch in nz.changes if not (ch["table"] == "claims" and ch["record_id"] == r[idf]
                                                               and ch["field"] == ".value")]
            if new != r:
                new["content_withheld"] = True
            rows[i] = new
    residue = nz.residue(tables, id_field)
    return tables, nz.changes, residue
