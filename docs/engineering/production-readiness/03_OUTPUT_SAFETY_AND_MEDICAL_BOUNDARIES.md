# 03 — Output safety and medical information boundaries (2026-12-04)

**Status:** PASS for all applicable output paths with deterministic tests. **Classes:** UNIT and INTEGRATION (real graph and app event serialisation), no LIVE.

## Gap found at the start of this sprint

| Gap | Before |
|---|---|
| Name variants | Exact whole-word matching only: "Glen Eagles", "K.P.J." and "GLEN-EAGLES" were not caught |
| Restricted provider in free text | Gleneagles was labelled only in medical options; travel, logistics, final-plan free text and links were not covered |
| Split streaming fragments | A name split across tokens ("Glen" + "eagles") would pass the per-event guard |
| Free-form keys | The SSE guard redacted string values only; a prohibited name in a dict key would survive |
| KB queries and record names | Used separate word sets from the output guard |

## Implemented: one authoritative matcher and one output boundary

All in `ai_service/src/agentic/policies/data_governance.py` unless noted.

**1. `provider_mentions(text)`:** the single matcher.
- It applies Unicode NFKD normalisation, removes accents, folds case, and treats every non-alphanumeric run as a separator.
- It joins up to 3 adjacent tokens. So "Glen Eagles", "glen_eagles", "Glëneagles" and "K.P.J." match; "Kpjx" and "Gleneaglesville" do not.
- `APPROVED_PROVIDER_ALIASES` is an explicit table and is **empty**. No KB record carries an alias field (checked), and no owner decision exists. Misspellings ("Glenegles") are **not guessed**.

**2. Used by every path:**

| Path | Mechanism | Effect |
|---|---|---|
| KB record names (`exclusion_reason`) | the matcher | prohibited or restricted record excluded |
| KB queries (`names_excluded_provider`) | the matcher | no other provider substituted |
| Planner structured options | `prohibited_provider_filter` / `restricted_provider_label` | KPJ option removed (other text withheld); Gleneagles option kept and labelled |
| **Every SSE event** (status, token, interrupt, result, error) | `main.sse` → `guard_output` | prohibited string → `WITHHELD_TEXT`; restricted string → inline label; a link naming a restricted provider → replaced, also inside a sentence |
| **Fail closed** | `main.sse` post-check | if a prohibited name survives (for example in a free-form key), the whole event becomes a withheld error event |
| **Token streaming** | `ProviderStreamGuard` + `main.guarded_token_event`, wired in the stream loop | a fragment that could start a provider name is held (≤ 64 chars) until the next chunk decides; flushed before the next status and at the end |
| Department model tokens | unchanged | never reach the user (tested) |
| Error and fallback responses | they are SSE events | same guard |

**Disposition-aware behaviour:**

| Category | Treatment |
|---|---|
| Prohibited (KPJ) | withheld |
| Restricted / quarantined (Gleneagles) | labelled "not in GoWell MY's approved data; unverified" |
| Unknown or model-named providers | stay model-suggested, are never matched to the catalogue and never marked verified (tested) |
| Withheld personal data (doctors) | never leaves the KB (category withheld) |

## Tests

`test_output_safety_boundary_20261204.py`, 40 tests, covering:

| Area | Cases |
|---|---|
| Name forms | exact, case, spacing, punctuation, accent, newline |
| False positives | none, including the typo case |
| Aliases | table empty; explicit entry only |
| KB records | name variants |
| Structured options | removed or labelled |
| Final plan | travel and logistics free text, an embedded link |
| Events | status, error, model refusal, token |
| Clean events | byte-for-byte unchanged |
| Free-form key | fail closed |
| Split fragments | 4 cases |
| Streaming | ordinary streaming not delayed; hold bounded; stream helper hold and release |
| Department tokens | suppressed |
| Unknown provider | not verified |

**Empty KB:** `test_empty_kb_abstention_20261204.py`. **Previous known-gap assertion:** updated to the closed requirement in `test_staged_live_lifecycle_20261204.py`; misspellings are still not guessed.

## Remaining limits (documented, not hidden)

1. **Owner-approved provider aliases** (e.g. a corporate full name) are not covered until added to the alias table with evidence (**OD-PR-03**).
2. **Checkpoint state** (persisted, server-side) holds planner text **before** the SSE boundary. The user never receives it unguarded, but operators with database access can read it. See doc 07 §data lifecycle.
3. **Matching is lexical.** A paraphrase that never names the provider ("the big hospital at Jalan Ampang") cannot be detected deterministically.
4. **Medical-information boundary:**
   - The clinical boundary (AG-11) declines diagnosis and treatment-suitability requests before any model call. It is unchanged and its tests pass.
   - This sprint made no change to medical content policy.
   - **Independent clinical review of the medical-information boundary has NOT been performed** (owner action).
