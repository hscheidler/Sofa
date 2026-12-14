---
schema: 1
id: sofa-d63b8383ba8beced5cdba58e7bb2694e
title: Refuse declared-profile mismatch at step start
type: task
created: '2026-12-13T09:30:00Z'
author: sofa
source: null
external_ref: sofa:task:sofa-d63b8383ba8beced5cdba58e7bb2694e
links:
- type: parent-child
  target: sofa-ga2ywqyollt3yz3r
- type: validates
  target: sofa-0fb3415a5340b1f9bfa14f7f3ffedc73
- type: validates
  target: sofa-50dd26f255cb446a5affb7a07602444f
- type: blocks
  target: sofa-a06fbdea76a6cdee86727382943c0775
- type: blocks
  target: sofa-5bk7rsmxc4e4fpai
attachments: []
---

In project_planner.plan after bindings and beside the stamp check (:327-329) and in implement.plan (:1195-1197): compare os.environ SOFA_DECLARED_PROFILE with recomputed declared; differ -> Refused naming both profiles; unset/empty -> Refused naming both profiles, not KeyError. Refuse never compares declared name to profile project. Add dc-5/dc-6 tests. Must hold: no model turn happens before refusal; stamp check order preserved.
