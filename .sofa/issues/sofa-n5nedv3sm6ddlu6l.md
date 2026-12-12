---
schema: 1
id: sofa-n5nedv3sm6ddlu6l
title: Handle a merge conflict during delivery as a first-class workflow outcome
type: chore
created: '2026-12-12T01:00:13Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

The `validate-and-merge` process integrates `origin/main` before merging (`promote.refresh_main` runs `git merge --ff-only origin/main`) and the `merge` step only routes a `fail` signal back to `rework`. A real conflict while integrating `main`, or a forge refusal because the head cannot be merged, is not a routed outcome: it surfaces as a raw git/forge failure with no defined step.

Add a merge-conflict outcome: detect the conflicted paths, record them on the work item, route to `rework`/`implement` at the conflict-relevant point, re-run `check-build` and return to review. Never force-push over `main`.

Acceptance: a branch that cannot fast-forward integrate `main` produces a machine-readable conflict outcome and re-enters the graph; a test covers the route.
