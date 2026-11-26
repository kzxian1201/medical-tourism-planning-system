# ai_service/src/agentic/models/recovery_evidence.py
"""System-owned recovery evidence registry (strict Q6, P7-RM-23).

A recovery PASS needs a credible, traceable source for the recovery period.
The medical planner's `required_recovery_days` is an LLM estimate and is never
that source, so the recovery check only uses an entry from this registry:

- loaded by code from `ai_service/src/data/recovery_evidence.json` (or from a
  path in the GOWELL_RECOVERY_EVIDENCE_PATH environment variable), never from
  model output;
- bound to a plan only through the plan's system-owned knowledge-base match
  (`catalogue_match.treatment.entity_id`), never through a model-written name;
- counted only when `status == "approved"` and the entry names its source
  (title plus URL or citation), the reviewer and the review date.

The shipped registry has no entries: no recovery source has been approved by
the owner yet (P7-OD-02). Until one is, every recovery check is INCOMPLETE.

Synthetic registries (the test suite and GOCARE_DEMO_MODE, whose plans are
fictional) may also bind an entry to a plan id. Every check they produce is
flagged evidence_synthetic and says it is not a medical source. A registry
loaded from a file is never synthetic and rejects plan-id bindings.
This module does not decide medical fitness; it records which reviewed source
a scheduling check relied on.
"""
from __future__ import annotations

import json
import logging
import os
import re
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from pydantic import Field, ValidationError, field_validator, model_validator

from .common import AgenticBaseModel

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "recovery_evidence.json"
PATH_ENV = "GOWELL_RECOVERY_EVIDENCE_PATH"
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class EvidenceStatus(str, Enum):
    APPROVED = "approved"
    PENDING = "pending"
    REVOKED = "revoked"


class RecoveryEvidence(AgenticBaseModel):
    """One reviewed source for the recovery period of one KB treatment."""
    evidence_id: str = Field(min_length=1)
    # The KB treatment this evidence is about (production binding).
    treatment_entity_id: Optional[str] = None
    # Synthetic registries only (tests, demo): the fictional plan it is about.
    synthetic_plan_id: Optional[str] = None
    min_recovery_days: int = Field(ge=0)
    source_title: str = Field(min_length=1)
    source_url: Optional[str] = None
    source_citation: Optional[str] = None
    reviewed_by: str = Field(min_length=1)
    reviewed_on: str
    status: EvidenceStatus = EvidenceStatus.PENDING
    notes: Optional[str] = None

    @field_validator("min_recovery_days", mode="before")
    @classmethod
    def _strict_int(cls, value: Any) -> Any:
        if type(value) is not int:
            raise ValueError("min_recovery_days must be an integer")
        return value

    @field_validator("reviewed_on")
    @classmethod
    def _date(cls, value: str) -> str:
        if not isinstance(value, str) or not _ISO_DATE.fullmatch(value.strip()):
            raise ValueError("reviewed_on must be YYYY-MM-DD")
        return value.strip()

    @model_validator(mode="after")
    def _traceable(self) -> "RecoveryEvidence":
        if not (self.source_url or self.source_citation):
            raise ValueError("an evidence entry needs a source_url or a source_citation")
        if not (self.treatment_entity_id or self.synthetic_plan_id):
            raise ValueError("an evidence entry needs a treatment_entity_id")
        return self

    @property
    def usable(self) -> bool:
        return self.status is EvidenceStatus.APPROVED


class RecoveryEvidenceRegistry:
    """Approved recovery evidence, looked up by KB treatment id."""

    def __init__(self, entries: Iterable[RecoveryEvidence] = (), origin: str = "in-memory",
                 rejected: int = 0, synthetic: bool = False) -> None:
        self.origin = origin
        self.rejected = rejected
        self.synthetic = synthetic
        self._entries: List[RecoveryEvidence] = list(entries)
        self._approved: Dict[str, RecoveryEvidence] = {}
        self._by_plan: Dict[str, RecoveryEvidence] = {}
        for entry in self._entries:
            if not entry.usable:
                continue
            # Two approved entries for one key: keep the larger period (the
            # conservative reading), never the smaller.
            for key, table in ((entry.treatment_entity_id, self._approved),
                               (entry.synthetic_plan_id if synthetic else None, self._by_plan)):
                if key:
                    current = table.get(key)
                    if current is None or entry.min_recovery_days > current.min_recovery_days:
                        table[key] = entry

    def __len__(self) -> int:
        return len(self._entries)

    @property
    def approved_count(self) -> int:
        return len(self._approved)

    def lookup(self, treatment_entity_id: Optional[str], plan_id: Optional[str] = None) -> Optional[RecoveryEvidence]:
        """The approved entry for the plan's KB treatment; for a synthetic registry
        only, else the one bound to the (fictional) plan id."""
        if isinstance(treatment_entity_id, str) and treatment_entity_id in self._approved:
            return self._approved[treatment_entity_id]
        if self.synthetic and isinstance(plan_id, str) and plan_id:
            return self._by_plan.get(plan_id)
        return None

    def lookup_plan(self, plan: Any) -> Optional[RecoveryEvidence]:
        """The approved evidence for a selected plan (by its system KB match)."""
        plan_id = plan.get("id") if isinstance(plan, dict) else getattr(plan, "id", None)
        return self.lookup(plan_treatment_id(plan), plan_id)

    @classmethod
    def from_file(cls, path: Path) -> "RecoveryEvidenceRegistry":
        """Load a registry file. Invalid entries are dropped (and logged), never fixed up.
        A missing or unreadable file gives an empty registry: no evidence, never a guess."""
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
        except FileNotFoundError:
            logging.warning("Recovery evidence registry not found at %s; no recovery check can pass", path)
            return cls(origin=str(path))
        except (OSError, ValueError) as exc:
            logging.error("Recovery evidence registry at %s is unreadable (%s); treated as empty", path, exc)
            return cls(origin=str(path))
        items = raw.get("entries", []) if isinstance(raw, dict) else []
        entries: List[RecoveryEvidence] = []
        rejected = 0
        for item in items if isinstance(items, list) else []:
            try:
                entry = RecoveryEvidence.model_validate(item)
                if entry.synthetic_plan_id or not entry.treatment_entity_id:
                    raise ValueError("a registry file binds evidence by treatment_entity_id only")
                entries.append(entry)
            except ValueError as exc:  # ValidationError is a ValueError
                rejected += 1
                msg = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
                logging.error("Rejected recovery evidence entry %r: %s",
                              item.get("evidence_id") if isinstance(item, dict) else item, msg)
        return cls(entries, origin=str(path), rejected=rejected)


_registry: Optional[RecoveryEvidenceRegistry] = None


def get_registry() -> RecoveryEvidenceRegistry:
    """The process registry, loaded once from the configured file."""
    global _registry
    if _registry is None:
        from ..config import demo_mode_from_env
        if demo_mode_from_env():
            from ..demo.scenario import demo_recovery_registry
            from ..demo.scripted_agents import refuse_in_production
            # Synthetic evidence never in production, even if start-up checks
            # were bypassed (review hardening).
            refuse_in_production()
            _registry = demo_recovery_registry()
            logging.warning("Demo mode: using the SYNTHETIC demo recovery evidence (not a medical source)")
            return _registry
        path = Path(os.environ.get(PATH_ENV) or DEFAULT_PATH)
        _registry = RecoveryEvidenceRegistry.from_file(path)
        logging.info("Recovery evidence registry %s: %d entries, %d approved, %d rejected",
                     _registry.origin, len(_registry), _registry.approved_count, _registry.rejected)
    return _registry


def set_registry(registry: Optional[RecoveryEvidenceRegistry]) -> None:
    """Replace the process registry (tests); None reloads from the file on next use."""
    global _registry
    _registry = registry


def plan_treatment_id(plan: Any) -> Optional[str]:
    """The plan's system-owned KB treatment id (catalogue_match), else None."""
    match = plan.get("catalogue_match") if isinstance(plan, dict) else getattr(plan, "catalogue_match", None)
    treatment = match.get("treatment") if isinstance(match, dict) else getattr(match, "treatment", None)
    entity = treatment.get("entity_id") if isinstance(treatment, dict) else getattr(treatment, "entity_id", None)
    return entity if isinstance(entity, str) and entity else None
