# Data dictionary: final_eval_v1 dataset

| File | Unit | Fields |
|---|---|---|
| `documents.jsonl` | one source document | `document_id`, `title`, `publisher`, `data_owner`, `source_url` (pinned revision URL for Wikipedia), `retrieved_at`, `published_at` (page "last updated", WDI "last updated" or Wikipedia revision date), `license`, `attribution_requirement` (the exact attribution text to reproduce), `allowed_use`, `source_type` (`official_open_data_table`, `official_open_data_metadata`, `intergovernmental_open_data_table`, `community_encyclopedia`), `verification_status`, `notes`, `content_hash` (sha256 of `text`), `text`, `n_chunks` |
| `chunks.jsonl` | one retrieval unit | `chunk_id` (`<document_id>#c<n>`), `document_id`, `title`, `text`, `words`, `license`, `verification_status`, `content_hash` |
| `sources.csv` | one source document | `documents.jsonl` without `text` |
| `exclusions.csv` | one rejected or reference-only candidate | `candidate_id`, `title`, `publisher`, `url`, `status` (`EXCLUDED` / `REFERENCE_ONLY`), `reason`, `checked_on`, `evidence` |
| `ground_truth.json` | one evaluation query | `query_id`, `category`, `query` (natural language), `keyword_query` (agent-style terms), `expected_answer`, `expected_answerability` (`ANSWERABLE`, `CONFLICTING_EVIDENCE`, `UNANSWERABLE`, `OUT_OF_SCOPE_CLINICAL`), `evidence_requirement`, `relevant_chunk_ids` (retrieval labels), `related_chunk_ids` (unanswerable only; not scored), `evidence` (verbatim quotes, each with its `chunk_id`), `absence_checks` (strings that must occur nowhere in the corpus), `annotation_notes` |
| `ground_truth_freeze.json` | the freeze | the sha256 of `ground_truth.json` and `chunks.jsonl`, recorded before any retrieval run |
| `ground_truth_review_sheet.csv` | one query | blank reviewer columns for the pending human review |
| `manifest.json` | the dataset | the version, chunking configuration, counts, slice hashes, and the hashes of `documents.jsonl` and `chunks.jsonl` |
| `slices/` | derived tables | small CC BY / CC BY-SA derivatives that `render` reads. `raw_hashes.json` holds the sha256 of every raw download, which are kept outside the repository |

## Verification status vocabulary

| Status | Meaning |
|---|---|
| `VERIFIED` | All three hold: the licence statement was read verbatim at the source, the content was retrieved from the official publisher's own file or API, and every rendered number is copied from that file. This does **not** mean GoWell MY has independently checked that the publisher's figures are correct. |
| `PARTIAL` | The licence is verified, but the content is community-edited and has not been checked against primary sources. |
| `UNVERIFIED` | Not used in this corpus. |
| `EXCLUDED` / `REFERENCE_ONLY` | See `exclusions.csv`. |

## Relevance labels

Labels are binary. A chunk is relevant when it holds evidence the expected answer needs. For a conflicting-evidence question, every conflicting chunk is relevant. Answer correctness and retrieval relevance are kept separate: retrieval metrics use only `relevant_chunk_ids`, and the expected answers have not been scored against any generated answer.
