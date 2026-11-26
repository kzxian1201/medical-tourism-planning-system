# Final execution authorization

2026-11-22. **Not granted.** This file holds the text the owner may send. It authorises nothing by existing.

## 1. Recommended text (Waves 1 to 3)

> I authorize the GoWell MY Authentication and Session Security programme, **Waves 1, 2 and 3**, as defined in `docs/execution/2026-11-22/authentication-final-audit/`, under these terms.
>
> **Decisions.** I approve the recommended values of AUTH-OD-03 (provisional), 06, 09, 11, 15, 16 (body, text, session and run limits), 18, 22 (wording only), 23 (S-a), 24 (boundary OEB-1, 3 GB gate), 25, 26 (`firebase-admin` 7.4.0, resolver first, K1), 27, 28, 29, 30 and 31 in `FINAL_OWNER_DECISION_REGISTER.md`. The ten earlier approvals stand. AUTH-OD-12, 13, 19, 20 and the rest of 16 and 22 remain open.
>
> **First step.** Create and restore-test backup B0, then one backup at each Wave start. Do not change existing backups.
>
> **Permitted.** Create, modify and remove only the files in `FINAL_FILE_CHANGE_MANIFEST.md` for Waves 1 to 3. Use PyPI for the resolver and the recorded installation only. Install into the project `.venv` only the recorded set, and only if no installed package changes. Run tests under OEB-1 when at least 3 GB RAM is free. Write evidence records.
>
> **Continue automatically** through ordinary steps and across a Wave whose exit criteria passed. **Stop and report** when: the resolver would change an installed package or K1 fails; before connecting live routes in Wave 2; an acceptance test fails or a negative control does not fail; a test change falls outside AUTH-OD-27; an unlisted file must change; RAM is below the gate for a required test; B3 is due.
>
> **Prohibited.** Real Firebase credentials, users, deletion or deployment; PostgreSQL 5432; live models; Studio; U3; opening `.env`; firewall, AppContainer, Docker or WSL changes; loading or deleting `.langgraph_api`; staging, committing or pushing; altering evaluation v1 or v1.1.
>
> I understand that network isolation is not proven, that nothing has been independently reviewed, that this is a single-process design, and that a local pass is not production readiness.

## 2. Variants
- **Wave 1 only:** name Wave 1 and AUTH-OD-03, 24, 25, 26.
- **All six Waves:** also approve AUTH-OD-12, 13, 19, 20 and the rest of 16 and 22; keep the stops before Wave 4 deletion code and before Wave 6.
- **Exceptions:** name them, for example "except AUTH-OD-23 = S-b" or "AUTH-OD-30 = cancel on disconnect".

## 3. What only the owner can do

> **Historical status (notice added 23 Nov 2026):** The B3 instruction in item 3 below predates owner decision OD-07 (B3 ON HOLD; `docs/execution/2026-11-23/v1.0-portfolio/OWNER_DECISION_REGISTER.md`) and is superseded by it. It must not be used to authorise or launch B3. Current prerequisites: `docs/execution/2026-11-23/v1.0-portfolio/REPRODUCIBLE_SETUP_AND_DEMO_GUIDE.md` §5.

1. Free RAM to 3 GB (closing VS Code probably suffices; save work first).
2. Check that `.env` does not set `LANGSMITH_TRACING_V2`, and note the values of `GOCARE_ENV` and `ENV` (before Wave 5). Do not send secrets.
3. Run B3 after the Wave 2 cutover, and supply the Firebase project id at launch.
4. Arrange an independent reviewer before any exposure.

## 4. Not covered by any variant
Hosting, exposure, PostgreSQL, real accounts, live models, network-isolation proof, independent review, deletion of historical data, framework upgrades.

## 5. Status after the owner briefing (2026-11-22 evening)
Waves 1 to 3 are authorised by the owner briefing, under its own terms (decision register section 8). The text in section 1 above was **not** the text sent; where they differ, the briefing governs. Waves 4 to 6 are not authorised. Execution is waiting on the RAM gate: see `IMPLEMENTATION_PROGRESS.md`.
