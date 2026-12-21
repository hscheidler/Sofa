---
name: group-operations
description: Group open operational diagnostic tasks whose changes touch the same code area into one implementation unit, preserving every member's requirement and provenance.
---

# Group operations tasks

One operations task describes one diagnostic gap. Several gaps often need changes in the same
files or component: one error reporting path, one store boundary, one runner event. Group those
tasks so one implementation covers the shared area, while keeping unrelated areas separate and
keeping the queue's priorities meaningful.

1. Read the current task's title, description, existing criteria, touchpoints and source defect.
   The supplied open operations tasks are candidates already ranked by shared file paths and
   wording; inspect the source when the overlap is not clear from the text. A shared area means
   the changes touch the same file, symbol, component boundary or test surface, not merely the
   same words in a title.

2. Select candidate ids whose changes one implementation can satisfy together without becoming an
   unrelated bundle. Prefer the smallest complete group: tasks that edit the same diagnostics
   path, event family or component. Report the combined repository paths in `touchpoints`.

3. Return `members` as an array of supplied open operations task ids to fold into this task (it
   may be empty), `touchpoints` for the combined change, and `evidence` naming the shared area.
   Do not invent ids, include the current task id, or merge tasks from different components only
   to reduce the queue length.
