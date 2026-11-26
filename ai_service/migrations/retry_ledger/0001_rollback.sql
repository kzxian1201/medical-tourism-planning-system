-- Wave-0 1C: rollback of retry ledger version 1.
-- Copied verbatim from docs/progress/w2-wave0-retry-architecture-contract.md section 16 (Decision D).
-- Status: DRAFT AWAITING OWNER SQL REVIEW (the 1C gate). Run manually by an operator, against a
-- disposable database only (Wave 1C/1D tests); production needs separate authorisation.
-- The application never runs this file.
-- Revert the application code first, so nothing references the ledger; checkpoint tables are untouched.
BEGIN;
DROP TABLE IF EXISTS gocare_retry_attempt, gocare_retry_chain, gocare_retry_plan, gocare_retry_schema;
COMMIT;
