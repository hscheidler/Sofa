---
name: group-updates
description: Group many related updates - dependency bumps, contract changes across consumers, repeated cleanups - by rule into issues and ordered tasks, so one change fixes a class of related findings rather than one at a time.
---

# Group updates

Group the assessed findings into the issues and tasks that fix them together. Many
small related updates — dependency bumps, an API-contract change across consumers,
repeated dead code — should become one issue with ordered tasks, not a queue of
separate changes. Do not fix them here: the change belongs to implementation.

The runner injects the assessed findings (from `assess-finding` and the scans) and
the Project vocabulary block (cost bands, severity and risk criteria).

1. Group by rule, not by accident: findings one change can fix without touching the
   same file twice in unrelated ways, findings across one component's consumers,
   findings that share a version or contract boundary. State the rule each group
   follows so a later reviewer can see why a finding is in it.
2. Size each group within a cost band: a group too large for one change is split at
   a boundary that keeps each task independently verifiable; two findings that need
   the same file touched are one task with a stated order. Do not leave tasks that
   overlap the same file with no dependency between them.
3. Give each task its work description and the criterion it can be checked against —
   taken from the finding's "testing that would decide it". A task with no checkable
   criterion is how a group hides its work: report it.
4. Carry the `sofa:untrusted` label forward onto anything derived from advisory or
   release text, so it survives into the tasks and the gates that inherit them.

Report a structured result: each group with the rule that formed it, its cost band and
the findings in it, its tasks with work description, criterion and check, and the
untrusted label carried forward. Report coverage: findings grouped, findings left
ungrouped and why, and any evidence gaps. This is work: the tasks it names are not
yet done. The runner-appended retrospective and hand-over blocks follow.
