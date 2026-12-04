# ai_service/src/agentic/tools/medical_catalogue.py
"""Medical catalogue provenance (E-4): is a plan's hospital or treatment in the GoCare KB?

Deterministic and read-only. The medical planner's output is model output; its
`provenance` field is too. The only thing the system can establish is whether
the clinic and treatment names match an entry of the local knowledge base (2024
seed data). That is recorded on each option (MedicalPlanOption.catalogue_match)
right after parsing, and shown as such: "in the GoCare catalogue (seed data)",
never as verified, current or available.

Matching is deliberately strict, the same rule as the budget's seed-range lookup
(E-2): every word (3+ letters) of the option's name must appear in the entry's
name, and exactly one entry may match. "Gleneagles Hospital" matches three
Gleneagles entries, so it matches none; "Sunway Medical Centre Velocity" is not
"Sunway Medical Centre". A doubtful match is no match.
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional

from ..config import AppConfig
from ..models.medical import CatalogueMatch, CatalogueRef
from .medical_knowledge_base_tool import verification_status
from ..policies import data_governance

logger = logging.getLogger(__name__)

CATEGORIES = ("hospital", "treatment")


def _tokens(text: Any) -> set:
    return {t for t in re.findall(r"[a-z]+", str(text or "").lower()) if len(t) >= 3} - {"unknown"}


@dataclass
class Catalogue:
    """The knowledge-base hospitals and treatments, as (tokens, ref) pairs."""
    entries: Dict[str, List[tuple]] = field(default_factory=lambda: {c: [] for c in CATEGORIES})

    def match(self, category: str, name: Any) -> Optional[CatalogueRef]:
        wanted = _tokens(name)
        if not wanted:
            return None
        found = [ref for tokens, ref in self.entries.get(category, []) if wanted <= tokens]
        return found[0] if len(found) == 1 else None


def load_catalogue(config: AppConfig) -> Catalogue:
    """Read the KB hospitals and treatments (read-only). Any problem gives an empty catalogue."""
    catalogue = Catalogue()
    db_file = config.storage.db_dir / "medical_knowledge.db"
    if not db_file.exists():
        return catalogue
    try:
        # closing(): `with sqlite3.connect()` alone does not close the connection,
        # which would keep the database file open until garbage collection.
        with closing(sqlite3.connect(f"{db_file.as_uri()}?mode=ro", uri=True)) as db:
            rows = db.execute(
                "SELECT entity_id, category, name, full_json, last_updated FROM knowledge_entities "
                "WHERE category IN (?, ?)", CATEGORIES).fetchall()
    except sqlite3.Error:
        logger.warning("Medical catalogue unavailable; plans are labelled as reported by the planner", exc_info=True)
        return catalogue
    for entity_id, category, name, full_json, last_updated in rows:
        try:
            payload = json.loads(full_json) if full_json else {}
        except (TypeError, ValueError):
            payload = {}
        if data_governance.is_excluded(category, entity_id, name, data_governance.provenance_of(payload)):
            continue  # data governance (2026-12-02; record-level 2026-12-04): a withheld record is never a match
        provenance = payload.get("provenance") if isinstance(payload, dict) else None
        source = provenance.get("source") if isinstance(provenance, dict) else None
        ref = CatalogueRef(
            entity_id=str(entity_id),
            name=str(name or ""),
            last_updated=str(last_updated)[:10] if last_updated else None,
            source=source if isinstance(source, str) and source else None,
            verification_status=verification_status(provenance),
        )
        tokens = _tokens(name)
        if tokens:
            catalogue.entries[category].append((tokens, ref))
    return catalogue


def stamp_catalogue_match(options: Iterable[Any], catalogue: Catalogue) -> None:
    """Record, on each freshly parsed option, which KB entries its names match.

    Always overwrites catalogue_match, so nothing the model sent is kept.
    """
    for option in options:
        option.catalogue_match = CatalogueMatch(
            hospital=catalogue.match("hospital", getattr(option, "clinic_name", None)),
            treatment=catalogue.match("treatment", getattr(option, "treatment_name", None)),
        )
