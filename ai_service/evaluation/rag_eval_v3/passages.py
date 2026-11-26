"""C2: passage-spec-1.0.0-draft chunker (R2.2 05; approved as the evaluation unit by A5).

Input is an operator-supplied, already sectioned capture (this module never fetches anything):

    {"source_id", "capture_id", "source_url", "captured_at", "content_sha256", "domain",
     "rights_id", "rights_class_at_capture", "attribution_text", "incident_ref",
     "sections": [{"heading", "landmark", "blocks": [{"type": "paragraph"|"list"|"table",
                                                      "text" | "items" | "rows"}]}]}

Implemented from the spec: §3 normalisation steps 1-3, 5-7 (step 4, HTML boilerplate removal, is the
capture tool's job: input is already sectioned; repeated blocks across pages of one domain ARE removed
here by normalised block hash, with the footer ``address`` exception); §4 boundaries, sentence splitter,
60-120 word target, 160 hard maximum, 12-word minimum, 1-sentence overlap, list/table handling; §5 ids;
§6 metadata; §7 logical hash; §8 fail-closed rights filter; §9 P-1, P-2 (errors) and P-3 (warning).

§8 rights filter (fail closed): text passages only for OPEN_LICENSE_APPROVED /
GOVERNMENT_OPEN_DATA_APPROVED with a recorded review, or ATTRIBUTION_REQUIRED with confirmed exclusions
and attribution text. Everything else yields metadata only; PROHIBITED (and any incident_ref, or the KPJ
domain) is excluded entirely. No rights class is assumed: an unknown class is excluded.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import defaultdict
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

SPEC_VERSION = "passage-spec-1.0.0-draft"
NORM_VERSION = "norm-1.0.0"
CHUNKER_VERSION = "chunker-1.0.0"
TARGET_MIN, TARGET_MAX, HARD_MAX, MIN_WORDS = 60, 120, 160, 12
TEXT_ALLOWED = ("OPEN_LICENSE_APPROVED", "GOVERNMENT_OPEN_DATA_APPROVED")
CONDITIONAL = ("ATTRIBUTION_REQUIRED",)
METADATA_ONLY = ("RIGHTS_UNCLEAR", "PERMISSION_REQUIRED", "RESTRICTED", "FACTUAL_REFERENCE_ONLY")
EXCLUDED_ENTIRELY = ("PROHIBITED",)
BLOCKED_DOMAINS = ("kpjhealth.com.my",)
ABBREVIATIONS = ("No.", "Dr.", "Sdn.", "Bhd.", "Jln.")
_QUOTES = {"‘": "'", "’": "'", "‚": "'", "‛": "'", "“": '"', "”": '"', "„": '"',
           "–": "-", "—": "-", "−": "-", " ": " "}


class CaptureRejected(ValueError):
    pass


def normalise(text: str | bytes) -> str:
    if isinstance(text, bytes):
        try:
            text = text.decode("utf-8")
        except UnicodeDecodeError:
            raise CaptureRejected("capture is not valid UTF-8; the encoding is never guessed") from None
    text = unicodedata.normalize("NFKC", text)
    text = "".join(_QUOTES.get(ch, ch) for ch in text)
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    return re.sub(r"\s+", " ", " ".join(l for l in lines if l)).strip()


def split_sentences(text: str) -> List[str]:
    """`. ! ?` + space + uppercase letter or digit; the abbreviation allow-list never ends a sentence."""
    out, start = [], 0
    for m in re.finditer(r"[.!?](?= [A-Z0-9])", text):
        end = m.end()
        if any(text[:end].endswith(a) for a in ABBREVIATIONS):
            continue
        out.append(text[start:end].strip())
        start = end
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return out


def _wc(s: str) -> int:
    return len(s.split())


def _windows(sentences: List[str]) -> List[str]:
    """Greedy 60-120 word windows, 1 sentence overlap, never above 160 words (long sentences are cut by words)."""
    units: List[str] = []
    for s in sentences:                                     # a single sentence above the hard maximum is cut
        words = s.split()
        units.extend(" ".join(words[i:i + HARD_MAX]) for i in range(0, len(words), HARD_MAX)) if len(words) > HARD_MAX \
            else units.append(s)
    if sum(_wc(u) for u in units) <= TARGET_MAX:
        return [" ".join(units)] if units else []
    out, i = [], 0
    while i < len(units):
        cur, n, j = [], 0, i
        while j < len(units) and (n < TARGET_MIN or n + _wc(units[j]) <= TARGET_MAX) and n + _wc(units[j]) <= HARD_MAX:
            cur.append(units[j]); n += _wc(units[j]); j += 1
        if not cur:                                         # cannot happen (units <= HARD_MAX), kept defensive
            cur, j = [units[i]], i + 1
        out.append(" ".join(cur))
        if j >= len(units):
            break
        i = j - 1 if j - 1 > i else j                       # 1-sentence overlap, always progressing
    return out


def _block_texts(block: Mapping) -> List[str]:
    kind = block.get("type")
    if kind == "paragraph":
        return _windows(split_sentences(normalise(block.get("text") or "")))
    if kind == "list":
        items = [normalise(x) for x in block.get("items") or [] if normalise(x)]
        joined = "; ".join(items)
        if _wc(joined) <= HARD_MAX:
            return [joined] if joined else []
        out, cur = [], []
        for it in items:
            if cur and _wc("; ".join(cur + [it])) > HARD_MAX:
                out.append("; ".join(cur)); cur = []
            cur.append(it)
        return out + (["; ".join(cur)] if cur else [])
    if kind == "table":
        rows = [" | ".join(normalise(c) for c in row) for row in block.get("rows") or []]
        if not rows:
            return []
        header, body = rows[0], rows[1:]
        if _wc(" / ".join(rows)) <= HARD_MAX:
            return [" / ".join(rows)]
        out, cur = [], []
        for r in body:                                       # split by rows, repeating the header row
            if cur and _wc(" / ".join([header] + cur + [r])) > HARD_MAX:
                out.append(" / ".join([header] + cur)); cur = []
            cur.append(r)
        return out + ([" / ".join([header] + cur)] if cur else [])
    raise CaptureRejected(f"unknown block type {kind!r}")


def rights_decision(capture: Mapping) -> Tuple[str, str]:
    """('TEXT' | 'METADATA_ONLY' | 'EXCLUDED', reason). Fail closed."""
    domain = (capture.get("domain") or "").lower()
    url = (capture.get("source_url") or "").lower()
    if any(d in domain or d in url for d in BLOCKED_DOMAINS):
        return "EXCLUDED", "blocked domain (PROHIBITED; INC-01)"
    if capture.get("incident_ref"):
        return "EXCLUDED", "incident_ref present"
    cls = capture.get("rights_class_at_capture")
    if cls in EXCLUDED_ENTIRELY:
        return "EXCLUDED", f"{cls}"
    if cls in TEXT_ALLOWED:
        if capture.get("rights_review_id"):
            return "TEXT", f"{cls} with recorded review"
        return "METADATA_ONLY", f"{cls} without a recorded rights review"
    if cls in CONDITIONAL:
        if capture.get("ogl_exclusions_confirmed") is True and capture.get("attribution_text"):
            return "TEXT", f"{cls}: exclusions confirmed, attribution present"
        return "METADATA_ONLY", f"{cls}: exclusions not confirmed or no attribution text"
    if cls in METADATA_ONLY:
        return "METADATA_ONLY", f"{cls}"
    return "EXCLUDED", f"unknown rights class {cls!r}"


def build_corpus(captures: Sequence[Mapping], evidence_anchors: Mapping[str, Tuple[str, str]] = None) -> dict:
    """Passages + metadata-only records + exclusions + manifest. ``evidence_anchors``: {evidence_id: (source_id,
    normalised excerpt)}; an anchor must be a substring of exactly one passage of its source, else an error."""
    passages: List[dict] = []
    metadata_only, excluded, errors = [], [], []
    seen_capture = set()
    # repeated blocks per domain (by normalised block hash), excluding footer address landmarks
    block_pages: Dict[Tuple[str, str], set] = defaultdict(set)
    for cap in captures:
        for sec in cap.get("sections") or []:
            if sec.get("landmark") == "address":
                continue
            for b in sec.get("blocks") or []:
                key = hashlib.sha256(normalise(repr(sorted(b.items()))).encode()).hexdigest()
                block_pages[(cap.get("domain") or "", key)].add(cap.get("source_id"))
    for cap in sorted(captures, key=lambda c: (str(c.get("source_id")), str(c.get("capture_id")))):
        cid = (cap.get("source_id"), cap.get("capture_id"))
        if None in cid or "" in cid:
            errors.append(f"capture without source_id/capture_id: {cid}")
            continue
        if cid in seen_capture:
            errors.append(f"duplicate capture {cid}")
            continue
        seen_capture.add(cid)
        decision, reason = rights_decision(cap)
        meta = {k: cap.get(k) for k in ("source_id", "capture_id", "source_url", "captured_at", "content_sha256",
                                        "rights_id", "rights_class_at_capture")}
        if decision == "EXCLUDED":
            excluded.append({"source_id": cap.get("source_id"), "capture_id": cap.get("capture_id"), "reason": reason})
            continue
        if decision == "METADATA_ONLY":
            metadata_only.append({**meta, "reason": reason})
            continue
        for s_ord, sec in enumerate(cap.get("sections") or [], start=1):
            heading = normalise(sec.get("heading") or "")
            texts: List[str] = []
            for b in sec.get("blocks") or []:
                key = hashlib.sha256(normalise(repr(sorted(b.items()))).encode()).hexdigest()
                if sec.get("landmark") != "address" and len(block_pages[(cap.get("domain") or "", key)]) >= 2:
                    continue                                 # repeated boilerplate block
                texts.extend(_block_texts(b))
            if not texts:
                continue
            if sum(_wc(t) for t in texts) < MIN_WORDS:
                texts = [" ".join(texts)]                    # a short section is one passage, never merged across
            for p_ord, text in enumerate(texts, start=1):
                passages.append({
                    "passage_id": f"P-{cap['source_id']}-{cap['capture_id']}-{s_ord:03d}-{p_ord:03d}",
                    "passage_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                    "text": text, "words": _wc(text),
                    "source_id": cap["source_id"], "capture_id": cap["capture_id"],
                    "source_url": cap.get("source_url"), "captured_at": cap.get("captured_at"),
                    "content_sha256": cap.get("content_sha256"), "section_heading": heading,
                    "section_ordinal": s_ord, "passage_ordinal": p_ord, "evidence_ids": [],
                    "category": cap.get("category"),
                    "rights_id": cap.get("rights_id"), "rights_class_at_capture": cap.get("rights_class_at_capture"),
                    "attribution_text": cap.get("attribution_text"), "incident_ref": None,
                    "spec_version": SPEC_VERSION, "norm_version": NORM_VERSION, "chunker_version": CHUNKER_VERSION})
    for ev, (source_id, excerpt) in sorted((evidence_anchors or {}).items()):
        needle = normalise(excerpt)
        hits = [p for p in passages if p["source_id"] == source_id and needle and needle in p["text"]]
        if len(hits) == 1:
            hits[0]["evidence_ids"].append(ev)
        else:
            errors.append(f"anchor {ev}: matches {len(hits)} passages (exactly 1 required)")
    logical = hashlib.sha256("".join(f"{p['passage_id']}:{p['passage_sha256']}\n"
                                     for p in sorted(passages, key=lambda x: x["passage_id"])).encode()).hexdigest()
    manifest = {"spec_version": SPEC_VERSION, "norm_version": NORM_VERSION, "chunker_version": CHUNKER_VERSION,
                "captures": sorted([{"source_id": c.get("source_id"), "capture_id": c.get("capture_id"),
                                     "content_sha256": c.get("content_sha256")} for c in captures],
                                   key=lambda x: (str(x["source_id"]), str(x["capture_id"]))),
                "passages": len(passages), "metadata_only": len(metadata_only), "excluded": len(excluded),
                "logical_sha256": logical}
    return {"passages": passages, "metadata_only": metadata_only, "excluded": excluded, "errors": errors,
            "manifest": manifest}


def partition_checks(passages: Sequence[Mapping], targets: Mapping[str, Iterable[str]]) -> dict:
    """§9: ``targets`` = {partition: passage_ids that are relevant targets}. P-1, P-2 errors; P-3 warnings."""
    by_id = {p["passage_id"]: p for p in passages}
    where: Dict[str, set] = defaultdict(set)
    keys: Dict[str, set] = defaultdict(set)
    pages: Dict[str, set] = defaultdict(set)
    errors, warnings = [], []
    for part, pids in targets.items():
        for pid in pids:
            if pid not in by_id:
                errors.append(f"target {pid} ({part}) is not a corpus passage")
                continue
            where[pid].add(part)
            keys[by_id[pid]["passage_sha256"]].add(part)
            pages[by_id[pid]["source_id"]].add(part)
    errors += [f"P-1: passage {pid} is a target in {sorted(parts)}" for pid, parts in sorted(where.items()) if len(parts) > 1]
    errors += [f"P-2: content_key {k[:12]} is a target in {sorted(parts)}" for k, parts in sorted(keys.items()) if len(parts) > 1]
    warnings += [f"P-3: source page {s} has targets in {sorted(parts)}" for s, parts in sorted(pages.items()) if len(parts) > 1]
    return {"errors": errors, "warnings": warnings}


def synthetic_captures_from_records(records: Sequence[Mapping]) -> List[dict]:
    """Synthetic captures from the author-written fictional corpus_v2 records (engineering use only).

    Each record becomes one capture with one section per data field. The rights class is set to
    OPEN_LICENSE_APPROVED with review id ``SYNTHETIC-AUTHOR-WRITTEN`` because the text is the project's own
    fictional writing; this is NOT a rights determination for any real publisher.
    """
    out = []
    for r in records:
        sections = [{"heading": r["name"], "landmark": "main", "blocks": [{"type": "paragraph", "text": r["name"]}]}]
        for field, value in (r.get("data") or {}).items():
            if isinstance(value, list):
                block = {"type": "list", "items": [str(v) for v in value]}
            else:
                block = {"type": "paragraph", "text": str(value)}
            sections.append({"heading": field, "landmark": "main", "blocks": [block]})
        text = repr(sections).encode("utf-8")
        out.append({"source_id": r["entity_id"], "capture_id": "SYN1", "source_url": None, "captured_at": None,
                    "content_sha256": hashlib.sha256(text).hexdigest(),
                    "domain": f"{r['entity_id']}.synthetic.invalid",        # one fictional provider per record
                    "rights_id": "SYNTHETIC", "rights_class_at_capture": "OPEN_LICENSE_APPROVED",
                    "rights_review_id": "SYNTHETIC-AUTHOR-WRITTEN", "attribution_text": None, "incident_ref": None,
                    "category": r["category"], "sections": sections})
    return out
