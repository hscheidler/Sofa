---
schema: 1
id: sofa-n5nedv3sm6ddlu6l
title: Handle a merge conflict during delivery as a first-class workflow outcome
type: chore
created: '2026-12-12T01:00:13Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-a2j6xudvom55hzdi
- type: blocks
  target: sofa-b6oh7cogs4x3gzea
- type: blocks
  target: sofa-d5kd5r6opvpmvoxx
- type: blocks
  target: sofa-f3b7665toxnrjp7k
- type: blocks
  target: sofa-fneiryfocrh3apao
- type: blocks
  target: sofa-iyozvbyf4prshkdo
- type: blocks
  target: sofa-jn47bb2qjx6icqal
- type: blocks
  target: sofa-prkulnydr3q3avtx
- type: blocks
  target: sofa-rqpcp3qn5lsm3uvd
- type: blocks
  target: sofa-umvfk2iirvsbd6ka
- type: blocks
  target: sofa-vdl3fxzhvdqt7zt3
- type: blocks
  target: sofa-zjjbjg2yfjecppo2
attachments: []
---

The `validate-and-merge` process integrates `origin/main` before merging (`promote.refresh_main` runs `git merge --ff-only origin/main`) and the `merge` step only routes a `fail` signal back to `rework`. A real conflict while integrating `main`, or a forge refusal because the head cannot be merged, is not a routed outcome: it surfaces as a raw git/forge failure with no defined step.

Add a merge-conflict outcome: detect the conflicted paths, record them on the work item, route to `rework`/`implement` at the conflict-relevant point, re-run `check-build` and return to review. Never force-push over `main`.

Acceptance: a branch that cannot fast-forward integrate `main` produces a machine-readable conflict outcome and re-enters the graph; a test covers the route.
