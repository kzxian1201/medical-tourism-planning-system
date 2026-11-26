"""Pooled, blind, exactly-double-annotated passage qrels (frozen specification 02, §3.3; U-3).

Repairs relative to R2.6 ``r26_validators.validate_qrels`` / ``agreement_report``:
- the annotator-count rule is EXACTLY 2 distinct annotators per pooled pair; 3+ is an error
  (R2.6 accepted 3+ and then silently left those pairs out of kappa);
- one annotator labelling the same pair twice is an error;
- ``hard_negative`` must be a real boolean (R2.6 coerced with ``bool()``, so "no" became True);
- the gold file must hold exactly one record per pooled pair: duplicates, extras and missing pairs
  are errors (R2.6 kept the last duplicate silently);
- gold needs ``resolution`` AGREED or ADJUDICATED; ADJUDICATED needs an adjudicator identity and
  timestamp; a disagreement must be ADJUDICATED; UNRESOLVED is always an error;
- blindness: labels and the pool export may not carry method, run, rank or score fields;
- the frozen pool must equal the union of every frozen method run's top-k (plus anchors), and each
  run is referenced by the sha256 of its output (traceable derivation);
- provenance: every label needs ``labelled_at``; agreement is computed only when every pair has
  exactly two labels, otherwise it is refused with counts (never computed on a silent subset).

Limits (stated in every report): identifiers cannot prove that two annotators, or the adjudicator, are
genuinely independent people. That needs external attestation.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

GRADES = (0, 1, 2)
REQUIRED_ANNOTATORS = 2
RESOLUTIONS = ("AGREED", "ADJUDICATED")
UNBLINDING_KEYS = frozenset({"method", "method_id", "methods", "run_id", "rank", "score", "source_method",
                             "retrieved_by", "position"})
LABEL_FIELDS = ("query_id", "passage_id", "annotator_id", "grade", "hard_negative", "blind", "rubric_version",
                "labelled_at")
GOLD_FIELDS = ("query_id", "passage_id", "grade", "hard_negative", "resolution")
INDEPENDENCE_LIMIT = ("Identifier checks only: distinct annotator/adjudicator ids do not prove that the people are "
                      "distinct or independent of the method author. External attestation is required.")

Pair = Tuple[str, str]


def _grade_ok(g: object) -> bool:
    return not isinstance(g, bool) and isinstance(g, int) and g in GRADES


def output_sha256(run_output: Mapping[str, Sequence[str]]) -> str:
    """Canonical hash of one method run's output {query_id: [passage_id, ...]} (order kept)."""
    canon = json.dumps({q: list(v) for q, v in sorted(run_output.items())}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def derive_pool(runs: Mapping[str, Mapping[str, Sequence[str]]], depth: Mapping[str, int],
                anchors: Mapping[str, Iterable[str]] = None) -> dict:
    """The judged pool: per query, the union of each method's top-``depth[method]`` plus anchors.

    Returns {"pairs": [{query_id, passage_id}...] (sorted, method-free), "provenance": {...}}.
    """
    if set(runs) != set(depth):
        raise ValueError("every run needs a depth and every depth a run")
    pairs = set()
    for method, out in runs.items():
        k = depth[method]
        if isinstance(k, bool) or not isinstance(k, int) or k < 1:
            raise ValueError(f"depth for {method} must be a positive integer")
        for qid, pids in out.items():
            pairs.update((qid, p) for p in list(pids)[:k])
    for qid, pids in (anchors or {}).items():
        pairs.update((qid, p) for p in pids)
    ordered = sorted(pairs)
    provenance = {"methods": {m: {"depth": depth[m], "output_sha256": output_sha256(runs[m])} for m in sorted(runs)},
                  "anchors_sha256": output_sha256({q: sorted(v) for q, v in (anchors or {}).items()}),
                  "pairs": len(ordered),
                  "pool_sha256": hashlib.sha256("\n".join(f"{q}\t{p}" for q, p in ordered).encode()).hexdigest()}
    return {"pairs": [{"query_id": q, "passage_id": p} for q, p in ordered], "provenance": provenance}


def validate_pool(pool: Sequence[Mapping], provenance: Mapping, runs: Mapping[str, Mapping[str, Sequence[str]]],
                  depth: Mapping[str, int], anchors: Mapping[str, Iterable[str]] = None,
                  frozen_methods: Sequence[str] = ()) -> List[str]:
    """The supplied pool must be exactly re-derivable from the saved runs and record their hashes."""
    p: List[str] = []
    missing_methods = sorted(set(frozen_methods) - set(runs))
    if missing_methods:
        p.append(f"pool: frozen methods without a run output: {missing_methods}")
    for r in pool:
        bad = UNBLINDING_KEYS & set(r)
        if bad:
            p.append(f"pool pair {r.get('query_id')}/{r.get('passage_id')} exposes {sorted(bad)} (pool must be blind)")
    dup = [k for k, v in Counter((r.get("query_id"), r.get("passage_id")) for r in pool).items() if v > 1]
    if dup:
        p.append(f"pool: duplicate pairs {sorted(dup)[:5]}")
    try:
        expected = derive_pool(runs, depth, anchors)
    except ValueError as exc:
        return p + [f"pool: cannot re-derive ({exc})"]
    have = {(r.get("query_id"), r.get("passage_id")) for r in pool}
    want = {(r["query_id"], r["passage_id"]) for r in expected["pairs"]}
    if have - want:
        p.append(f"pool: {len(have - want)} pair(s) not produced by any frozen run or anchor")
    if want - have:
        p.append(f"pool: {len(want - have)} run/anchor pair(s) missing from the pool")
    for m, info in expected["provenance"]["methods"].items():
        rec = (provenance.get("methods") or {}).get(m) or {}
        if rec.get("output_sha256") != info["output_sha256"]:
            p.append(f"pool provenance: {m} output hash does not match the saved run")
        if rec.get("depth") != info["depth"]:
            p.append(f"pool provenance: {m} depth does not match")
    if provenance.get("pool_sha256") != expected["provenance"]["pool_sha256"]:
        p.append("pool provenance: pool_sha256 does not match the re-derived pool")
    return p


def validate_qrels(pool: Iterable[Mapping], labels: Iterable[Mapping], gold: Iterable[Mapping], rubric_version: str,
                   *, method_authors: Iterable[str] = (), adjudicators: Optional[Iterable[str]] = None) -> List[str]:
    """Problems with the labels and the adjudicated gold. Empty list = rule set passed."""
    p: List[str] = []
    pool = list(pool)
    pool_pairs = {(r.get("query_id"), r.get("passage_id")) for r in pool}
    if not pool_pairs:
        p.append("pool is empty")
    authors = set(method_authors)
    by_pair: Dict[Pair, List[Mapping]] = defaultdict(list)
    annotators = set()
    for r in labels:
        pair = (r.get("query_id"), r.get("passage_id"))
        missing = [f for f in LABEL_FIELDS if f not in r or r.get(f) in (None, "")]
        if missing:
            p.append(f"label {pair}: missing {missing}")
        bad = UNBLINDING_KEYS & set(r)
        if bad:
            p.append(f"label {pair}: exposes {sorted(bad)}; qrels must be method-blind")
        if not _grade_ok(r.get("grade")):
            p.append(f"label {pair}: grade {r.get('grade')!r} not one of {GRADES}")
        if not isinstance(r.get("hard_negative"), bool):
            p.append(f"label {pair}: hard_negative must be true/false, got {r.get('hard_negative')!r}")
        if r.get("blind") is not True:
            p.append(f"label {pair} by {r.get('annotator_id')}: not blind")
        if r.get("rubric_version") != rubric_version:
            p.append(f"label {pair}: rubric {r.get('rubric_version')!r} != frozen {rubric_version!r}")
        if r.get("annotator_id") in authors:
            p.append(f"label {pair}: annotator id is a method author id")
        annotators.add(r.get("annotator_id"))
        by_pair[pair].append(r)
    for pair in sorted(by_pair, key=str):
        ids = [r.get("annotator_id") for r in by_pair[pair]]
        if len(ids) != len(set(ids)):
            p.append(f"pair {pair}: the same annotator labelled it more than once")
    for pair in sorted(pool_pairs, key=str):
        n = len({r.get("annotator_id") for r in by_pair.get(pair, [])})
        if n != REQUIRED_ANNOTATORS:
            p.append(f"pair {pair}: {n} annotator(s); exactly {REQUIRED_ANNOTATORS} required")
    for pair in sorted(set(by_pair) - pool_pairs, key=str):
        p.append(f"pair {pair}: labelled but not in the frozen pool")

    gold = list(gold)
    gold_count = Counter((g.get("query_id"), g.get("passage_id")) for g in gold)
    for pair, n in gold_count.items():
        if n > 1:
            p.append(f"gold {pair}: {n} records; exactly one required")
        if pair not in pool_pairs:
            p.append(f"gold {pair}: not in the frozen pool")
    for pair in sorted(pool_pairs - set(gold_count), key=str):
        p.append(f"gold {pair}: missing")
    allowed_adj = None if adjudicators is None else set(adjudicators)
    for g in gold:
        pair = (g.get("query_id"), g.get("passage_id"))
        missing = [f for f in GOLD_FIELDS if f not in g or g.get(f) in (None, "")]
        if missing:
            p.append(f"gold {pair}: missing {missing}")
        if not _grade_ok(g.get("grade")):
            p.append(f"gold {pair}: grade {g.get('grade')!r} invalid")
        if not isinstance(g.get("hard_negative"), bool):
            p.append(f"gold {pair}: hard_negative must be true/false")
        res = g.get("resolution")
        if res not in RESOLUTIONS:
            p.append(f"gold {pair}: resolution {res!r} (unresolved or invalid)")
        rs = by_pair.get(pair, [])
        votes = {(r.get("grade"), r.get("hard_negative")) for r in rs}
        disagree = len(votes) > 1
        adj = g.get("adjudicator_id")
        if disagree and res != "ADJUDICATED":
            p.append(f"gold {pair}: annotators disagree; must be ADJUDICATED")
        if res == "ADJUDICATED":
            if not adj:
                p.append(f"gold {pair}: ADJUDICATED without adjudicator identity")
            if not g.get("adjudicated_at"):
                p.append(f"gold {pair}: ADJUDICATED without adjudicated_at")
            if adj and adj in {r.get("annotator_id") for r in rs}:
                p.append(f"gold {pair}: adjudicator is also an annotator of this pair")
            if adj and adj in authors:
                p.append(f"gold {pair}: adjudicator id is a method author id")
            if adj and allowed_adj is not None and adj not in allowed_adj:
                p.append(f"gold {pair}: adjudicator is not the designated independent reviewer")
        if res == "AGREED":
            if disagree:
                pass                                       # already reported above
            elif rs and (g.get("grade"), g.get("hard_negative")) != next(iter(votes)):
                p.append(f"gold {pair}: AGREED but differs from the annotators' common label")
    return p


def agreement_report(labels: Iterable[Mapping]) -> dict:
    """Pre-adjudication agreement, descriptive only (U-3). Refused unless every pair has exactly two labels."""
    by_pair: Dict[Pair, List[Mapping]] = defaultdict(list)
    for r in labels:
        by_pair[(r.get("query_id"), r.get("passage_id"))].append(r)
    counts = Counter(len(v) for v in by_pair.values())
    base = {"interpretation": "descriptive only (U-3); not evidence of reliability", "pairs_by_label_count": dict(counts),
            "independence_limit": INDEPENDENCE_LIMIT}
    if not by_pair:
        return {**base, "status": "NOT_EVALUABLE", "reason": "no labels"}
    if set(counts) != {REQUIRED_ANNOTATORS}:
        return {**base, "status": "REFUSED", "reason": "every pair must have exactly 2 labels; agreement is not "
                                                        "computed on a subset"}
    a, b, ha, hb = [], [], [], []
    for pair in sorted(by_pair, key=str):
        x, y = sorted(by_pair[pair], key=lambda r: str(r.get("annotator_id")))
        a.append(x["grade"]); b.append(y["grade"]); ha.append(x["hard_negative"]); hb.append(y["hard_negative"])
    confusion = Counter(zip(a, b))
    return {**base, "status": "COMPUTED", "pairs": len(a),
            "grade_raw_agreement": round(sum(x == y for x, y in zip(a, b)) / len(a), 4),
            "grade_cohen_kappa": cohen_kappa(a, b),
            "hard_negative_raw_agreement": round(sum(x == y for x, y in zip(ha, hb)) / len(ha), 4),
            "hard_negative_cohen_kappa": cohen_kappa(ha, hb),
            "grade_confusion": {f"{i}|{j}": confusion.get((i, j), 0) for i in GRADES for j in GRADES}}


def cohen_kappa(a: Sequence, b: Sequence) -> Optional[float]:
    """Unweighted Cohen's kappa; None when undefined (expected agreement 1: no label variation)."""
    if len(a) != len(b) or not a:
        raise ValueError("need two equal-length, non-empty label sequences")
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    if pe == 1:
        return None
    return round((po - pe) / (1 - pe), 4)


def gold_grades(gold: Iterable[Mapping]) -> Dict[str, Dict[str, dict]]:
    """{query_id: {passage_id: {grade, hard_negative}}} from a validated gold file."""
    out: Dict[str, Dict[str, dict]] = defaultdict(dict)
    for g in gold:
        out[g["query_id"]][g["passage_id"]] = {"grade": g["grade"], "hard_negative": g["hard_negative"]}
    return dict(out)
