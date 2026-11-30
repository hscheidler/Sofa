---
name: related-tasks
description: Find open tasks the same change could solve before implementing one task, and say which of them belong in this change, so one implementation, one verification loop and one review cover several tasks.
---

# Find related tasks

Run before implementing one task. Decide which other open tasks this same
change would also finish. Do not implement, do not change the code base, do
not write the plan: the plan exists, and its touchpoints decide what this
change can honestly cover.

The runner injects the Project vocabulary block: cost bands with their touchpoint
criteria and budget class, and the risk level's effects. Batch against those.
If the block is missing, stop and report a configuration error.

1. Read the task you are about to implement: its parent issue, its work
   description, its done criteria, its plan's touchpoints by name, and its
   cost band. Record what the change already promises to touch and what it
   promises not to change.

2. Search the store deterministically for candidates, and record each query
   with the size of the set it searched:
   - sibling tasks under the same issue
   - open tasks whose plan names the same files, symbols or build scripts
   - items this task blocks or is blocked by, and items that link to it
   - `operations` tasks whose diagnostic would be added by these touchpoints
   - `rework` items whose defect lies inside this task's touchpoints
   - `ready-for-implementation` items of the same component, by priority order
   Only items without open blockers are candidates: the store offers only
   those, and a blocked task cannot be finished by this change whatever else
   holds.

3. Test each candidate against one question: would this task's done criteria
   hold once this change is merged? Answer from the criteria and the touchpoints,
   not from titles.
   - yes, and the work needs nothing outside this plan's touchpoints: related
   - yes, but it needs work outside them: not related — that work is a
     different change; record it as adjacent
   - the same root problem, one fix resolves both: a duplicate, not related;
     link it and let the store's dedupe rules decide

4. Refuse the batch, with the reason, when any of these hold:
   - the candidate's work contradicts this change's design or its promised
     unchanged behaviour: batching would decide a design question silently
   - the candidate is a different class (a defect being fixed under an
     enhancement that does not cause it)
   - the candidate carries `sofa:untrusted` and this change's isolation does
     not already carry it
   - the union of touchpoints crosses into the next cost band: the batch costs
     more than the budget this task was scheduled under, so report the band it
     would need and leave the split to the runner and the plan step
   - the batch would hold tasks whose acceptance tests may not be edited by the
     same change: list each task's protected tests instead

5. Merge what survives. The batch is one change carrying several tasks: keep
   every task's own done criteria and its own acceptance tests, and say which
   criterion each is checked against, so the loop-back can report per task
   rather than per change. A task whose criteria this change cannot be shown to
   meet does not belong in the batch.

6. Link the batch with the store's related link type, one entry per task, each
   with the one-line reason it belongs. Links are per task, never one note for
   the whole batch: if the runner splits the change later, the links must be
   splittable too.

7. Estimate the batch: count the union's touchpoints and components against the
   bands, and state whether the band changed. Report any task you expected to
   batch and did not, with its rejection reason, so the next change can pick it
   up without re-searching.

8. Record every other task you found but did not batch, with its queue and link
   type, as a finding for the runner: work discovered during a step is filed,
   not fixed and not dropped.

Return a structured result: the tasks batched with the reason each belongs and
the criterion each is checked against, the candidates rejected with one reason
each, the queries run with set sizes, the batch's cost band before and after,
the union's touchpoints, and the adjacent work left out. If batching needed a
real trade-off, emit the expert-request block instead of resolving it. Report
coverage: what you searched, what you read, and what you could not reach. The
runner-appended retrospective and hand-over blocks follow: the hand-over is
what the implementer reads first, and it names the tasks this change must
finish together.
