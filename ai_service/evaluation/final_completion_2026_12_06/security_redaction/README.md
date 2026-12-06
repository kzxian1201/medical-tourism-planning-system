# Evidence redaction erratum ER-REDACT-2026-12-06

**What:** personal identifiers in evaluation evidence that had already been pushed.
- the developer machine hostname, in the JUnit XML `hostname` attribute;
- the OS username, in local temp/profile paths captured in test output;
- one Google `gsessionid` URL parameter, in Serper search-result redirect links in `ai_service/evaluation/final_architecture_closure_2026_12/external_tools/results/live_tool_probe_2026-12-04.json`.

**Change:** exact token substitution in 57 files (hostname → `REDACTED-HOST`, username → `REDACTED-USER`, session value → `REDACTED`). Nothing else changed; each file was checked byte for byte. 14 manifests were re-pinned (59 entries), each in the byte form it originally hashed. Every changed manifest verifies the same number of entries as before.

**Auditability:** Git history was not rewritten. The originals stay in earlier commits, and every `old_sha256` in `evidence_redaction_errata_2026-12-06.json` still verifies against them. That also means **the values remain readable in the history already pushed to `origin`.** This erratum removes them from the current tree only.

**Session identifier:**
- It was embedded by Google in redirect links returned by the Serper API (Serper's upstream search session), not by any owner browser or Google account.
- Its validity was not tested; the identifier was not used.
- It is treated as **potentially exposed**.
- The owner holds no control over that session, so no owner-side revocation is available. Its lifetime was not verified.
