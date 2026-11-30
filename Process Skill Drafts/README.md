# Process step skill drafts

These are drafts, not installed skills. Each directory contains a standalone
`SKILL.md` with agent-skills-style metadata. Install only after checking the
target agent's discovery rules.

These skills drive process steps in [Requirements.md](../Requirements.md):
they classify, reproduce, plan, and route one work item at a time. They
assume a work-item store (see Appendix B: Beads) with link types, priorities,
and a status vocabulary; the project's configuration supplies the vocabulary
and bands.

| Step | Skill |
|---|---|
| 1b/1h: separate defects from enhancements; classify, prioritize, estimate | [classify-work-items](classify-work-items/SKILL.md) |
| 1b/1h: identify duplicates | [identify-duplicates](identify-duplicates/SKILL.md) |
| 1c: reproduce the defect (sensor) | [reproduce-defect](reproduce-defect/SKILL.md) |
| 1c/1e: create an implementation plan and generate tasks (guide) | [plan-and-tasks](plan-and-tasks/SKILL.md) |
| 1d step 2, and 1c/1h after reproduce: turn diagnostic gaps into Operations tasks | [diagnostic-improvements](diagnostic-improvements/SKILL.md) |

All skills are single-item: batching and queue draining belong to the
process runner, not to the skill. The runner also appends the shared
[Common Activity Blurbs](../Common%20Activity%20Blurbs/README.md) to every
inferential step; step skills do not restate retrospective, hand-over, or
expert-request blocks.

## Evaluate rather than assume

Run these skills with the models and stores actually used on representative
items with known answers: clear defects, enhancements that are really fixes
to unspecified problems, refactoring requests, near-duplicates that are not
duplicates, ambiguous items, defects that reproduce on one platform only,
reports whose artifacts are needed to reproduce, and defects that do not
reproduce at all. Record wrong categories, wrong link types, invented
likelihoods, missed duplicates, closed-on-guess decisions, tests written from
the observed symptom instead of the contract, missing-information defects
filed as unreproducible without a question for the reporter, task splits that
overlap the same file without a dependency, and criteria no verifier can
check as defects in the skill. Cost, context size, and wall-clock time belong
to the same experiment. See [2c. A/B Experiments for Skill Changes](../Requirements.md).

## Open items from writing these skills

- Step order disagrees between [1c](../Requirements.md) (plan and tasks, then
  "Define done") and [1e](../Requirements.md) ("Define done", then plan and
  tasks). Task criteria must not contradict the issue's criteria, so one order
  is right and the other looks like a copy slip; pick one and say why.
- "Define done" as its own step still needs a skill: it owns the issue-level
  criteria and, where risk says so, the acceptance tests written before
  implementation.
- `plan-and-tasks` reads the cost band to size tasks, so the classify step
  must run first in both processes; 1c lists classify before plan, 1e lists it
  before "Define done" and plan. State the dependency in the process
  definition, not in the skill.
- The Operations queue has one producer in [Requirements.md](../Requirements.md):
  1d's second step, for defects that failed to reproduce. Diagnostic gaps found
  elsewhere have no consumer. Suggested insertion, after the reproduce step in
  1c and 1h:
  `- Step (sensor): Diagnostic coverage. When reproduction needed information
  the code base does not produce itself, or left diagnostic gaps, create
  Operations tasks for the diagnostics that would have made the next
  occurrence detectable and diagnosable at the customer.`
  and change 1d's second step to run the same skill rather than re-deriving the
  improvements. The skill, not this note, decides what a task is.
