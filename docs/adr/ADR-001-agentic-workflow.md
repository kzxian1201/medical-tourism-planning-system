# ADR-001: Agentic workflow, not an autonomous multi-agent system

- Status: Accepted
- Date: 2026-11-01

## Context

GoCare plans medical trips: hospital and treatment selection, visa, flights,
accommodation, local logistics and budget. The FYP version (tag
`fyp1-submission`) used a single LangChain `AgentExecutor` that decided which
tool to call next (up to 40 iterations). The current version uses LangGraph
with three sequential subgraphs (medical, travel, logistics).

Two broad designs were possible:

1. An autonomous agent, or a supervisor routing between agents, where the
   model decides the order of steps.
2. A workflow whose order is fixed in code, with LLM-driven steps inside each
   stage.

## Decision

GoCare is an **agentic workflow**: the stage order and routing are defined in
code (LangGraph conditional edges), and each stage may contain a tool-using
agent. Business rules (budget, dates, recovery periods, visa documents, data
freshness) are enforced by deterministic code, not by prompts. Human
confirmation points are explicit graph interrupts.

## Reasons

- The domain has a known, safety-relevant order: requirements, medical
  options, provider confirmation, then travel and logistics. Letting a model
  reorder these steps adds risk without adding value.
- Predictability and auditability matter more than flexibility for medical
  travel. Fixed paths are easier to test (every route can have a test) and to
  explain to users.
- Rules written only in prompts are not guaranteed to be followed. The
  baseline verifier prompt, for example, passes plans when data is missing.
  Deterministic checks can be unit-tested and fail closed.
- More agent handoffs increase state-passing and error-compounding risk.
  Three stages is a manageable number.

## Where LLMs are used

| Step | Responsibility |
|---|---|
| Free text to structured requirements; asking for missing information | LLM |
| Hospital filtering and ranking | Structured query and deterministic scoring; LLM writes the explanation |
| Budget, dates, recovery, visa documents, freshness | Deterministic rules (`policies/`) |
| Questions outside the knowledge base | Agent with web search; results marked unverified |
| Final narrative | LLM, grounded in structured results with sources |
| Treatment suitability, quotes, surgery dates, fitness to fly | Hospital or clinician, never the system |

## Consequences

- The policy engine must be wired into the graph as gates after each stage.
- Human-in-the-loop moves from static `interrupt_before` breakpoints to
  `interrupt()` with validated resume values.
- The project is described as an agentic workflow, not as autonomous
  multi-agent collaboration.
- If a later evaluation shows that a stage benefits from more autonomy (for
  example open-ended research), that stage can contain an agent without
  changing the overall workflow.
