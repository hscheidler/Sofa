---
schema: 1
id: sofa-yq6iprrd77agmloc
title: scheduling.planning_order declares an order nothing reads, so it goes stale
  on every graph change
type: chore
created: '2026-12-14T20:18:39Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-h2izi47xiaojtv7l
attachments: []
---

# scheduling.planning_order declares an order nothing reads, so it goes stale on every graph change

## Observed

`sofa-876882f29bee5d112c0b57ccdcece77e` ("Declare planning_order in both profiles and validate it") was held after
six step failures. The declared `scheduling.planning_order` in `config/process/process.sofa.yaml` was derived
against `validate-and-merge: adversarial-review -> merge`. Main then gained the `merge-conflict` step and changed
the graph to `merge-conflict -> adversarial-review -> merge`. After the merge step merged main into the task
branch, the served order changed but the declared list did not, so the protected guard
`test_planning_order_equals_the_served_step_reversal` failed and the merge checks failed. The correction rounds
did not regenerate the list.

Verified at the fixed head: inserting `validate-and-merge.merge-conflict` after
`validate-and-merge.adversarial-review` turns the guard green; nothing else changes.

## Root cause

`grep -rn planning_order src/` shows the key is **only validated** (`src/sofa/profile.py:258-270`) and read by no
scheduler code. The served emission order is still computed by `project_planner.steps()` from the profile graphs.
So `planning_order` is a hand-maintained duplicate of a derived value: correct only until any planning graph
changes, at which point every in-flight task that carries it fails its guard and cannot self-correct (the
implementer has no instruction to re-derive it, and main keeps moving).

This will recur for any task that touches a planning graph while this declaration exists.

## Expected

One of:

- the scheduler reads `scheduling.planning_order` as the authoritative order (so declaring it has a runtime
  effect), or
- `planning_order` is derived, not declared: the profile omits it and `project_planner` emits it, so it can never
  disagree with the served order, or
- if it must stay declared, the merge/correction path re-derives it from the merged graphs (or the guard failure
  routes to a regeneration step) instead of leaving an unregenerable stale list.

## Acceptance

- A change to any planning graph does not leave `planning_order` (or its successor) inconsistent with the
  served order without a path that fixes it: either no such declaration exists, or the guard's failure is
  repaired by a step that regenerates it.
- A task that adds a value duplicating derived state carries a criterion that the value cannot drift (a
  generator, or a guard whose failure the pipeline can repair).
