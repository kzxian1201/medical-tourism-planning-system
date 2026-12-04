-- Rollback of the durable session registry, schema version 1.
-- Status: DRAFT AWAITING OWNER SQL REVIEW. Run manually by an operator; the application never runs this file.
-- Revert the application to the memory-only registry first (POSTGRES_URI empty). Dropping this table makes
-- every stored session unreachable (owner lookup is lost); the LangGraph checkpoint tables are not touched.
BEGIN;
DROP TABLE IF EXISTS gowell_session;
DROP TABLE IF EXISTS gowell_session_schema;
COMMIT;
