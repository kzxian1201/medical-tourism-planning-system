# IC-1 design record (written BEFORE any code change, 2026-12-02)

Pre-change snapshot: `pre_change_snapshot/` (the two files to be edited, with SHA-256; both already carried
uncommitted 1 Dec work, which is preserved).

## Root cause

1. `medical_knowledge_base_tool._lookup`: for ranked strategies (bm25, and dense/hybrid when an encoder is
   registered) every record of the category is ranked by shared words (bm25 OR semantics) or vector similarity.
   `hip replacement` shares `replacement` with `Knee Replacement Surgery`, so the knee record is returned. The success
   message then says "Retrieved N matching knowledge entities" - the same text as the strict keyword path.
2. Nothing in the runtime compares a procedure's identity with the requested one:
   - the tool only sees the planner's query, never the user's request;
   - `medical_catalogue.stamp_catalogue_match` stamps a plan's `catalogue_match.treatment` by name alone, so a knee
     plan offered for a hip request is labelled as the catalogue's knee record;
   - `graph.classify_intent` decides only planning / blocked / unrecognised;
   - intent sovereignty (OD-2) is enforced only for origin and destination fields.
3. The keyword default hides the defect: strict AND rejects `hip replacement` against the knee record.

## Code paths

User request (`state.user_input`, `profile.current_trip.medical_purpose`) -> `medical_subgraph._prepare_medical_inputs`
-> planner model -> `medical_knowledge_base(category, query)` -> `_lookup` -> ToolMessage -> structured
`MedicalPlanningOutput` -> `node_medical_planner`: `stamp_recovery_provenance`, `stamp_catalogue_match`,
`gate_options` -> approval pause.

## Enforcement points (two, both deterministic, one shared rule)

A new module `policies/treatment_identity.py` holds one reviewed vocabulary and one rule:

- signature(text) = (anatomical sites, procedure kinds), read from a small reviewed term table
  (e.g. hip, knee, heart; replacement/arthroplasty, bypass, transplant, fertility/IVF, screening).
- compare(requested, candidate):
  - **INCOMPATIBLE** if both name sites and the sites are disjoint, or both name procedure kinds and the kinds
    are disjoint;
  - **COMPATIBLE** if there is no conflict, at least one overlap, and every dimension the request names is also
    named by the candidate;
  - otherwise **UNDETERMINED** (unknown procedure, ambiguous wording, candidate silent on a named dimension).

Point A, KB tool (retrieval boundary), category `treatment` only, all strategies: records INCOMPATIBLE with the
query are removed before the top-K cut and listed in a new `rejected_incompatible` field; they are never called a
match. Ranked strategies get an honest message ("ranked candidates ... not confirmed matches"); each ranked result
reports how many query terms it contains. The keyword message is unchanged.

Point B, planner output boundary (`node_medical_planner`, right after parsing): each option's `treatment_name`
and its stamped catalogue treatment are compared with the user's requested treatment (`medical_purpose`, else the
user request text). INCOMPATIBLE options are removed. If none remain, the attempt ends as a terminal,
user-fixable stop (code `treatment_intent_mismatch`): no option is kept, nothing is substituted, nothing is retried.
UNDETERMINED options are kept (the rule cannot judge them; the approval pause remains the guard for those), so an
unknown or ambiguous request is never rejected by guesswork.

## Why both points

Point A alone removes misleading evidence, but the model could still propose the knee procedure from its own
knowledge; Point B is the user-intent boundary and does not depend on the model or on the human pause. Point B
alone would leave the tool telling the model that a knee record "matches" a hip query.

## Compatibility

- Keyword default: strict AND already excludes disjoint-site records, so expected behaviour is unchanged; the filter
  can only remove records.
- Hospital, doctor, accommodation, visa, airport categories: untouched.
- No new state key, no model-schema change for the planner's structured output, no new dependency.
- New optional `KnowledgeBaseOutput.rejected_incompatible` (default empty) and per-result `_query_terms_found` on
  ranked results only.
- Risk: a request naming two sites ("knee, not hip") accepts either; a vocabulary gap yields UNDETERMINED (kept).

## Test cases (to be added)

Rule: hip->hip, knee->knee, hip->knee, knee->hip, ambiguous wording, unknown procedure, synonyms
(arthroplasty, CABG), kind conflict on the same site. Tool: bm25 hip query excludes knee record; keyword
unchanged; no matching record; unknown procedure; rejected ids reported; honest ranked message. Planner (real graph,
scripted model): hip request + knee plan -> no option, code `treatment_intent_mismatch`; knee request + knee plan
-> pause as before; mixed options -> only compatible kept; unknown request -> option kept; KB returns no valid
match -> no plan invented.
