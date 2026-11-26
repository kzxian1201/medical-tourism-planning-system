# Stage 0 — Demo blocker fixes DB-1 / DB-2: acceptance record

Part of the E phase (branch `overhaul/2026-11`). Base: `045948d`. Not committed (owner decision D-6):
the changes are in the working tree on top of `045948d`.

**Status: ACCEPTED** by the project owner on 2026-11-16, in conversation ("Stage 0 Owner Acceptance;
proceed to E-3"). This repository record was written on 2026-11-17 from that decision; it adds no new
acceptance. Concept Demo milestone, not production readiness.

## What Stage 0 fixed
- **DB-1, knowledge-base lookup.** The medical knowledge-base tool selected a `conflict_warning` column
  that the real database (built by `rag_setup.py`) never had, so every live lookup failed silently. The
  tool now reads the column only when `PRAGMA table_info` shows it and otherwise selects
  `NULL AS conflict_warning`, keeping the JSON-first fallback order
  (`ai_service/src/agentic/tools/medical_knowledge_base_tool.py`). No migration; the database was not
  changed (sha256 `0784932f…` unchanged).
- **DB-2, booking wording.** The final page no longer says "✅ Scheduled / ✅ Arranged" for logistics
  that are only suggestions: "Included in plan · not booked" / "Not included", plus the line "GoCare
  suggests options only; it does not book or confirm these services"
  (`frontend/components/displays/FinalizedPlanDisplay.tsx`).

## Evidence
- `ai_service/test/agentic/test_kb_schema_compat.py` (fixture database built with `rag_setup.py`'s own
  table definition).
- `frontend/test/c1_final_plan.test.mjs` C1-F01–F06: the six strict gap markers for the booking wording
  were removed because they now pass; open strict C1 gaps went from 60 to 54.
- Suite totals at acceptance were reported in the conversation of 2026-11-16 and are not restated here.

## Limitations
- The knowledge base remains 2024 seed data (labelled as such since E-4).
- Only the wording changed for logistics; nothing in GoCare books or confirms services.
