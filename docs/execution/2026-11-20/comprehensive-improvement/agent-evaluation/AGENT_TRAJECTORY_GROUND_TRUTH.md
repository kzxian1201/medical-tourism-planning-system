# Agent trajectory ground truth

Derived from the implementation (`graph.py:397-449`, subgraphs, `main.py:450-744`) and the accepted
requirements. This is the reference trajectory against which scenarios are written; where the code and a
requirement could disagree, the bound test is the arbiter and the disagreement is listed below.

## Top-level graph (IMPLEMENTED)
```
START → input_guard ─(refused)→ close_early → output_guard → END
            └→ medical_dept [reserve → planner]
                  ─(failed / far over budget)→ close_early
                  └→ ⏸ travel_dept [planner + verifier]
                        ─(failed / missing details)→ close_early
                        └→ ⏸ logistics_dept [check_travel_verified → planner → attempt]
                              └ route_after_logistics → ⏸ finalize | close_early
finalize → output_guard → END            (⏸ = static interrupt_before)
```
Routing functions: `route_after_medical` (`graph.py:325`: stopped, budget stop, no options, needs review →
close_early), `route_after_travel` (`:343`), `route_after_logistics` (`:371`: no accepted PASS for the pair →
close_early). A budget stop ends the run at close_early; choosing a listed plan afterwards re-enters through
`aupdate_state(..., as_node="medical_dept")` (`main.py:530`).

## Resume path (IMPLEMENTED, R3)
`POST /chat/stream` → decision parsed → `_select` / `_redo` validate against the paused step →
`aupdate_state` (with `as_node` for redo) → `astream_events(None, version="v2")` resumes to the next pause.
Free text at a pause: no state write, the same pause is re-sent.

## Per-transition ground truth
| From | Event | To | Must not | Bound evidence |
|---|---|---|---|---|
| input_guard | refused input | close_early | reach medical_dept | AE-03 |
| medical_dept | options produced | pause before travel_dept | skip the pause | AE-01, AE-13 |
| pause (medical) | valid plan id | travel_dept | accept a flight/other-step id | AE-15 |
| pause (any) | free text | same pause | resume or finalize | AE-13 |
| travel_dept | missing origin | asks user | search flights | AE-04 |
| logistics_dept | travel not verified | INCOMPLETE | plan logistics | logistics `check_travel_verified` |
| logistics_dept | failed | close_early (FAILED) | offer for approval | AE-18 |
| pause (finalize) | approve without accepted PASS for pair | needs review | plan_finalized | AE-19 |
| any planner | transient error | retry ≤ 3 | 4th attempt | AE-08 |

## Not ground truth (not specified anywhere)
Which tools a **live** planner calls, in which order and how often, inside its `create_agent` loop. Only
the allow-list and call limits are specified. Therefore expected_tool_calls is `NOT_SPECIFIED` for planner
scenarios; defining it needs owner input and live traces.
