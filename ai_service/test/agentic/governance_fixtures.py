"""Test-only provenance builders for the staged/live lifecycle (2026-12-04, final architecture sprint).

`promoted_provenance` builds the provenance of a FICTIONAL record that passes `data_governance.promotion_gate`
(LIVE_APPROVED). It exists so tests can show that an eligible record is returned while an excluded one never is. It
is not evidence about any real provider: every value names a test fixture and example.org. Never used by runtime code.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, Optional


def promoted_provenance(entity_id: str, today: Optional[date] = None, **overrides: Any) -> Dict[str, Any]:
    day = (today or date.today()) - timedelta(days=10)
    promotion = {
        "entity_id": entity_id,
        "origin": "TEST FIXTURE: fictional record (no real entity)",
        "claim_evidence": [{"field": "name", "source_url": "https://example.org/fixture"}],
        "rights_basis": "TEST FIXTURE: fictional provider agreement",
        "redistribution_permitted": True,
        "last_verified_on": day.isoformat(),
        "approval": {"approved_by": "test-owner", "approved_on": day.isoformat(), "method": "owner_approval",
                     "evidence_ref": "TEST-FIXTURE-APPROVAL"},
        "audit_history": [{"on": day.isoformat(), "event": "promoted (test fixture)"}],
    }
    promotion.update(overrides.pop("promotion", {}))
    prov = {"source": "Fictional provider agreement (test fixture)", "source_url": "https://example.org/fixture",
            "is_mock_data": False, "rights_status": "provider_agreement", "verification_status": "partial",
            "promotion": promotion}
    prov.update(overrides)
    return prov
