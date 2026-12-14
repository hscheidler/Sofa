---
schema: 1
id: sofa-gxfo5slum7wswacq
title: Declare the merge-conflict step, or a conflicted merge strands the task
type: chore
created: '2026-12-14T07:22:46Z'
author: sofa
source: null
external_ref: null
links:
- type: duplicates
  target: sofa-n5nedv3sm6ddlu6l
attachments: []
---

# Declare the `merge-conflict` step, or a conflicted merge strands the task

## Observed

PR #119 ("Record conflict and run resolver turn with 3-way diff") set `Promoter.merge` to route a conflict it
finds while integrating main to a **resolver step**:

- `src/sofa/promote.py:49` `CONFLICT = "merge-conflict"`; on `integrate_main` conflicts it calls
  `self.project_validate(task, m, CONFLICT)` → the item gets `next_step=merge-conflict` and a
  `sofa:next-merge-conflict` cursor; `resolve_conflict()` runs the resolver turn and the contract/keys are in
  `delivery.py` (`DELIVERY_CONTRACTS["merge-conflict"]`) and `implement.py` (`STEP_KEYS["merge-conflict"]`).

But that step is **not declared anywhere the controller reads**:

- `config/process/process.sofa.yaml` `steps:` table has no `merge-conflict`; the `validate-and-merge` graph is
  `adversarial-review -> merge` and lists no `merge-conflict`.
- `sofa.controller.workflow(repo)` returns **32 steps** with **no `validate-and-merge.merge-conflict`**.
- `config/gateway`-independent: `process.mvp.yaml` likewise lacks it.

So the item is `ready` in the store but **no worker can ever claim it** — it is stranded forever.

Live: 5 items pushed to `next_step=merge-conflict` (all `ready: True`, cursor `sofa:next-merge-conflict`, never
claimed): `sofa-9b06dca…` (#120), `sofa-9c69aecf…` (#129), `sofa-ce7875cda…` (#77), `sofa-e796460b9ad…` (#80),
`sofa-fc225d06…` (#126).

Note this is **not** the same as `profile.py:273`'s required route `("validate-and-merge","merge","conflict",
"rework")` (pinned by `test_profile.py:649`), which covers the *forge* refusing the merge — a different path.

## Expected

`merge-conflict` is a first-class validate-and-merge step:
- declared in the `steps:` table of both shipped profiles with its inputs/effects, and present in the
  `validate-and-merge` graph so the controller builds `validate-and-merge.merge-conflict`;
- reachable from `merge` on an integration conflict (the route the code already takes), and returning to
  `adversarial-review` on `resolved` (the code already does `project_validate(task, m, REVIEW)`);
- a test pins that the workflow contains `validate-and-merge.merge-conflict` and that a conflicted merge reaches a
  claimable step (not `next_step` set to an undeclared name).

## Acceptance

- `sofa.controller.workflow()` contains `validate-and-merge.merge-conflict` for the Sofa profile.
- A conflicted integration moves the item to a step the controller claims; the resolver turn runs; `resolved`
  re-enters review; an unresolvable conflict parks with the round cap instead of stranding.
