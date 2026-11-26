# E-4 — Medical catalogue provenance: acceptance record

Part of the E phase (branch `overhaul/2026-11`). Base: `045948d`. Not committed (owner decision D-6).

**Status: ACCEPTED — CLOSED** by the project owner on 2026-11-16, in conversation ("E-4 Final Owner
Acceptance"), including the wording clarification and test E4-12. This repository record was written on
2026-11-17 from that decision; it adds no new acceptance. Concept Demo milestone, not production
readiness.

## What E-4 does
- Each freshly parsed medical option gets a system-owned `catalogue_match`
  (`models/medical.py` `CatalogueMatch` / `CatalogueRef`, hidden from the LLM and frontend schemas,
  kept in checkpoints) from a deterministic, read-only matcher (`tools/medical_catalogue.py`): every
  word (3+ letters) of the clinic or treatment name must appear in exactly one knowledge-base entry;
  ambiguous names match nothing. The model's own `provenance` field is never used to raise a label.
- Option cards and the final plan show where each medical detail comes from (`lib/planView.ts`
  `medicalSources`): "Name listed in the GoCare knowledge base · seed data, not a live record; other
  details are not from this record (seed record dated …, not a verification date)", "Name reported by
  the planning assistant · not verified", "Indicative estimate … not a quote", Unknown, or "Synthetic
  demo data". Nothing is labelled verified.

## Evidence (at acceptance, as stated in the owner's acceptance)
- E-4 backend 25 passed (`ai_service/test/agentic/test_e4_medical_catalogue.py`); E-4 frontend 12/12
  (`frontend/test/e4_catalogue_labels.test.mjs`, backend-generated fixture
  `frontend/test/fixtures/e4_backend_catalogue.json`).
- Full backend 1,533 passed / 9 skipped / 4 xfailed; full frontend 254/254; TypeScript 0 errors;
  build 11/11; open C1 gaps 54.

## Limitations
- A match is a name match against 2024 seed data only.
- Strict matching labels a real catalogue hospital written differently as "reported".
- No doctor provenance (doctors are not part of the medical plan payload).
