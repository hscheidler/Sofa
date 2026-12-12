---
schema: 1
key: labels-and-cursors
created: '2026-12-12T07:38:34Z'
expires: null
status: active
source: []
links:
- architecture
- component-controller
- inventory
supersedes: []
---

The label vocabulary that drives routing (all start with "sofa:").

  sofa:q-<queue>          a work item's queue (internal-issues, internal-enhancements, refactoring, ktlo,
                          unreproducible-defects, ready-for-implementation, pull-request, failed-work, ...)
  sofa:next-<step>        the cursor: which step claims the item next
  sofa:step-pending       set after a step projects; the entry step excludes it
  sofa:step:<name>        command-workflow step label
  sofa:retry:<step>:N     the retry counter for a failed step (held at the cap)
  sofa:needs-inspection   held for a person after the retry cap or a forced stop
  sofa:waiting            blocked on a manual gate (human-gate)
  sofa:q-<x> on tasks     e.g. sofa:q-pull-request

The entry step of each process (separate-defects, worktree) is claimed by its queue alone and carries no
cursor. cmd: controller.ready(), failed_issue(), decisions.
