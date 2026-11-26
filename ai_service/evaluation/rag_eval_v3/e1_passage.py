"""C4: passage-level E1 runner (frozen specification 02, §2-§3, §6).

Runs the INSTALLED retrieval implementations from ``rag_method_v2`` (R0 production tool on a temporary
SQLite copy; S1 FTS5 BM25; S2 FTS5 trigram; V1 char-n-gram TF-IDF; H1 = RRF(S1,V1); H2 = RRF(S1,S2)) over a
passage corpus, unchanged. Nothing is tuned here: parameters are those fixed in rag_method_v2.

Scoring rules (frozen spec 02):
- M1 nDCG@5 / Recall@k / MRR@10 / P@3 are scored only for queries with >= 1 grade-2 unit. Queries whose
  judged units are grade-1 only are NOT_SCORED for these metrics and counted as ``partial_only``.
  Grade-1 units still add gain to nDCG where a grade-2 unit exists. Unjudged units count as grade 0 and
  the unjudged rate among returned top-k units is reported.
- M2 R0 is the production REFERENCE: reported at K=3 only (its list is top 3), never selectable, never in
  a paired comparison. Candidates are compared with S1 (candidate reference) at the same K values.
- M4 control hard-negative rate (controls with a labelled hard negative in the top 3 / controls with >= 1
  labelled hard negative) is a different measure from the control any-return rate (controls with >= 1
  returned unit / all controls). Each has its own denominator; neither is an abstention metric.
- U-1: the full eligible pool is primary; the unflagged subset is sensitivity analysis. U-2: OOS queries are
  reported separately and never pooled into the primary aggregates.
"""
from __future__ import annotations

import math
import statistics
import tempfile
import time
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence

from ai_service.evaluation.rag_method_v2 import run_rag_method_eval_v2 as v2
from .qrels import derive_pool

CANDIDATES = ("S1", "S2", "V1", "H1", "H2")
METHODS = ("R0",) + CANDIDATES
DEPTH = {"R0": 3, **{m: v2.TOP for m in CANDIDATES}}
KS = (1, 3, 5)


def _records(passages: Sequence[Mapping]) -> List[dict]:
    """Adapter: the v2 method classes index ``name`` + ``data`` values; a passage contributes its text only."""
    return [{"entity_id": p["passage_id"], "category": p["category"], "name": "", "data": {"text": p["text"]}}
            for p in passages]


def retrieve(passages: Sequence[Mapping], queries: Sequence[Mapping]) -> dict:
    """One full run of every method. Returns {"runs": {m: {qid: [pid...]}}, "latency_ms": {m: [..]}}."""
    records = _records(passages)
    runs: Dict[str, Dict[str, List[str]]] = {m: {} for m in METHODS}
    latency: Dict[str, List[float]] = {m: [] for m in METHODS}
    with tempfile.TemporaryDirectory(prefix="gowell-e1-passage-", ignore_cleanup_errors=True) as tmp:
        built = {"S1": v2.Lexical(records, "unicode61 remove_diacritics 2"), "S2": v2.Lexical(records, "trigram", 3),
                 "V1": v2.CharVector(records), "R0": v2.Production(records, Path(tmp))}
        try:
            for q in queries:
                got = {}
                for m in ("R0", "S1", "S2", "V1"):
                    t0 = time.perf_counter()
                    got[m] = built[m].search(q["category"], q["query_text"])
                    latency[m].append((time.perf_counter() - t0) * 1000)
                for m, parts in (("H1", ("S1", "V1")), ("H2", ("S1", "S2"))):
                    t0 = time.perf_counter()
                    got[m] = v2.rrf(*(got[x] for x in parts))
                    latency[m].append((time.perf_counter() - t0) * 1000 + sum(latency[x][-1] for x in parts))
                for m in METHODS:
                    runs[m][q["query_id"]] = [pid for pid, _ in got[m]][:DEPTH[m]]
        finally:
            built["R0"].close()
    return {"runs": runs, "latency_ms": latency}


def _dedupe(seq: Sequence[str]) -> List[str]:
    return list(dict.fromkeys(seq))


def score_query(returned_units: Sequence[str], judged: Mapping[str, Mapping], ks=KS) -> dict:
    """Metrics for one query. ``judged``: {unit_id: {"grade": 0|1|2, "hard_negative": bool}}."""
    ret = _dedupe(returned_units)
    grades = {u: j["grade"] for u, j in judged.items()}
    rel = {u for u, g in grades.items() if g == 2}
    hn = {u for u, j in judged.items() if j.get("hard_negative") is True}
    row: Dict[str, object] = {"returned": ret, "returned_any": bool(ret),
                              "has_grade2": bool(rel), "partial_only": not rel and any(g == 1 for g in grades.values()),
                              "unjudged_in_top5": sum(1 for u in ret[:5] if u not in judged), "top5_len": len(ret[:5]),
                              "has_labelled_hard_negative": bool(hn),
                              "hard_negative_in_top3": bool(set(ret[:3]) & hn) if hn else None}
    if rel:
        for k in ks:
            row[f"recall@{k}"] = len(set(ret[:k]) & rel) / len(rel)
        row["precision@3"] = len(set(ret[:3]) & rel) / 3
        row["precision@5"] = len(set(ret[:5]) & rel) / 5
        row["grade2_in_top5"] = bool(set(ret[:5]) & rel)
        row["mrr@10"] = next((1.0 / i for i, u in enumerate(ret[:10], 1) if u in rel), 0.0)
        dcg = sum((2 ** grades.get(u, 0) - 1) / math.log2(i + 1) for i, u in enumerate(ret[:5], 1))
        ideal = sorted(grades.values(), reverse=True)[:5]
        idcg = sum((2 ** g - 1) / math.log2(i + 1) for i, g in enumerate(ideal, 1))
        row["ndcg@5"] = dcg / idcg if idcg else 0.0
    return row


def _mean(values: List[float]) -> Optional[float]:
    return round(sum(values) / len(values), 4) if values else None


def aggregate(rows: Mapping[str, Mapping], queries: Sequence[Mapping], method: str) -> dict:
    """Aggregates for one method over the given queries (rows keyed by query_id)."""
    answer = [q for q in queries if not q.get("control")]
    controls = [q for q in queries if q.get("control")]
    scored = [rows[q["query_id"]] for q in answer if rows[q["query_id"]]["has_grade2"]]
    ks = (3,) if method == "R0" else KS
    metrics = {f"recall@{k}": _mean([r[f"recall@{k}"] for r in scored]) for k in ks}
    if method != "R0":
        metrics.update({"ndcg@5": _mean([r["ndcg@5"] for r in scored]), "mrr@10": _mean([r["mrr@10"] for r in scored]),
                        "precision@3": _mean([r["precision@3"] for r in scored]),
                        "precision@5": _mean([r["precision@5"] for r in scored])})
    hn_den = [rows[q["query_id"]] for q in controls if rows[q["query_id"]]["has_labelled_hard_negative"]]
    top5 = sum(rows[q["query_id"]]["top5_len"] for q in queries)
    return {"metrics": metrics,
            "n_answerable": len(answer), "n_scored": len(scored), "n_not_scored": len(answer) - len(scored),
            "n_partial_only": sum(1 for q in answer if rows[q["query_id"]]["partial_only"]),
            "not_scored_ids": sorted(q["query_id"] for q in answer if not rows[q["query_id"]]["has_grade2"]),
            "control_hard_negative_rate": {"numerator": sum(1 for r in hn_den if r["hard_negative_in_top3"]),
                                           "denominator": len(hn_den)},
            "control_any_return_rate": {"numerator": sum(1 for q in controls if rows[q["query_id"]]["returned_any"]),
                                        "denominator": len(controls)},
            "unjudged_rate_top5": {"numerator": sum(rows[q["query_id"]]["unjudged_in_top5"] for q in queries),
                                   "denominator": top5},
            "reference_only": method == "R0"}


def recompute(rows_by_method: Mapping[str, Mapping[str, Mapping]], queries: Sequence[Mapping]) -> dict:
    """Aggregates from saved per-query rows only (used by manifest.verify_recompute)."""
    primary = [q for q in queries if not q.get("out_of_scope")]
    unflagged = [q for q in primary if not q.get("flagged")]
    oos = [q for q in queries if q.get("out_of_scope")]
    return {m: {"full_pool": aggregate(rows, primary, m), "unflagged_sensitivity": aggregate(rows, unflagged, m),
                "out_of_scope_report_only": aggregate(rows, oos, m) if oos else None}
            for m, rows in sorted(rows_by_method.items())}


def paired_vs_s1(rows_by_method: Mapping[str, Mapping[str, Mapping]], queries: Sequence[Mapping]) -> dict:
    """Descriptive paired differences of candidates vs S1 (R0 excluded). No significance claim (U-1)."""
    ids = [q["query_id"] for q in queries if not q.get("control") and not q.get("out_of_scope")
           and rows_by_method["S1"][q["query_id"]]["has_grade2"]]
    out = {}
    for m in CANDIDATES[1:]:
        for metric in ("recall@3", "ndcg@5"):
            a = [rows_by_method["S1"][i][metric] for i in ids]
            b = [rows_by_method[m][i][metric] for i in ids]
            out[f"{m}_vs_S1_{metric}"] = (v2.bootstrap_diff(a, b) if ids else {"n": 0})
            out[f"{m}_vs_S1_{metric}"]["interpretation"] = "descriptive; no statistical significance claimed"
    return out


def evaluate(passages: Sequence[Mapping], queries: Sequence[Mapping], gold: Mapping[str, Mapping[str, Mapping]],
             unit_of: Callable[[str], str] = lambda pid: pid, repeats: int = 3) -> dict:
    """Run ``repeats`` times; score the first; check determinism; latency = median over repeats per query."""
    if repeats < 1:
        raise ValueError("repeats must be >= 1")
    unknown_cat = sorted({q["category"] for q in queries} - {p["category"] for p in passages})
    runs = [retrieve(passages, queries) for _ in range(repeats)]
    identical = all(r["runs"] == runs[0]["runs"] for r in runs[1:])
    first = runs[0]["runs"]
    rows = {m: {q["query_id"]: score_query([unit_of(p) for p in first[m][q["query_id"]]], gold.get(q["query_id"], {}))
                for q in queries} for m in METHODS}
    latency = {}
    for m in METHODS:
        per_q = [statistics.median(r["latency_ms"][m][i] for r in runs) for i in range(len(queries))]
        s = sorted(per_q)
        latency[m] = {"p50_ms": round(statistics.median(s), 3) if s else None,
                      "p95_ms": round(s[max(0, math.ceil(0.95 * len(s)) - 1)], 3) if s else None, "n": len(s),
                      "repeats": repeats, "status": "REPORT_ONLY (U-4)"}
    pool = derive_pool(first, DEPTH)
    return {"runs": first, "rows": rows, "aggregates": recompute(rows, queries), "paired_vs_S1": paired_vs_s1(rows, queries),
            "latency": latency, "relative_latency_vs_S1": {m: (round(latency[m]["p50_ms"] / latency["S1"]["p50_ms"], 3)
                                                               if latency["S1"]["p50_ms"] else None) for m in METHODS},
            "repeats_identical": identical, "pool": pool, "categories_without_passages": unknown_cat}


def select(aggregates: Mapping, entry_met: bool) -> dict:
    """Selection is only made in a qualifying run; R0 is never eligible. Otherwise NO_SELECTION."""
    if not entry_met:
        return {"selected": None, "status": "NO_SELECTION", "reason": "run is not a qualifying E1 run"}
    raise NotImplementedError("formal selection conditions (a)-(e) are applied by the owner-signed protocol; "
                              "no qualifying run exists")
