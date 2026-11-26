# Architecture decision matrix

No architecture is universally superior; the choice depends on task shape and the cost of a wrong action.

| Architecture | Best use cases | Known weaknesses | Operational risks | Complexity | Evidence confidence |
|---|---|---|---|---|---|
| A Fixed workflow | known, ordered steps with approvals (GoWell's medical → travel → logistics) | rigid; extra tool calls; cannot adapt to new intents | low; predictable cost | low | high (production tests) |
| B LLM router | many independent intents, cheap single hop | trusts the model's route and claims | mis-routing, unsupported claims | low-medium | stand-ins only |
| C Agent loop | open-ended exploration, research | loops, repeated calls, unsupported claims; needs caps | cost spikes, non-termination without caps | medium | stand-ins only |
| D Hybrid (model proposes, code disposes) | model flexibility where actions or claims have consequences | more code; guards must be maintained with the domain | guard drift if rules change without tests | medium-high | pattern shown by construction; production guards tested |

## GoWell decision (unchanged; no production change)
Keep the fixed graph with model-driven departments and deterministic guards (A + D). Reasons: approval
steps are mandatory, the task order is fixed, and every consequential claim (price, verification, recovery,
finalization) is already guarded. Revisit B/C only if open-ended intents are added, and then only behind D-style guards.
