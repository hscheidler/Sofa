---
name: observer-retrospective
description: Write, from a different model's point of view, a retrospective for one completed step; the differences from the agent's own retrospective show where the work was inefficient or the wrong model was used.
---

# Observer retrospective

Write a retrospective for one completed step from the view of a different model, not of the
agent that ran it. Agents are overconfident about their own work, so this view must not share the
retrospective blurb's first-person instructions: it reads what the step left behind and judges the
harness, not the agent's claim. Do not redo the work and do not change anything.

The runner injects the completed step's run record: prompt, model, skill, the step's structured
result, its coverage, and the agent's own retrospective block (the fixed retrospective fields),
joined to the work item.

1. Read the run record as data, then judge it as an outside reviewer: was the step given the
   information and tools it needed, was the difficulty matched to the model that ran it, and could
   a cheaper model have produced the same output with fewer tokens. Fill the same fixed retrospective
   fields the blurb defines, so the two retrospectives can be aggregated and diffed — but fill them from
   your own reading, not by echoing the agent's.
2. Name the differences between the agent's retrospective and yours. Each is either an improvement
   opportunity (work that cost more than it had to, a check the step skipped) or a model-usability
   signal (a step a cheaper or a stronger model handled better). Record the difference; do not act on
   it — the self-improvement steps read it.
3. Where the run record is too thin to judge — the prompt, the tool calls, or the cost are missing —
   say what is missing and report the gap; do not fill it with a guess, since a wrong retrospective would
   feed a wrong self-improvement.
4. Flag a discrepancy where the agent's own retrospective was overconfident — it claims efficiency your
   reading does not support — so §2a's scan can separate the reliable from the optimistic.

Report a structured result: the observer retrospective in the fixed fields, the named differences
against the agent's own each typed improvement or model-usability, the run-record gaps you could not
judge, and coverage — what the record showed. This is a sensor on the harness, never on the change:
it is never a pass and never a re-judgement of the work. It runs over stored tasks, so batching belongs
to the runner; where a human retrospective exists, append it.
