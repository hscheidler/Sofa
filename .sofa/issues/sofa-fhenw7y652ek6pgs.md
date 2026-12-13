---
schema: 1
id: sofa-fhenw7y652ek6pgs
title: Confirm the sofa report all-time core and CLI
type: chore
created: '2026-12-12T01:00:14Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-mmdns76clyutn557
- type: blocks
  target: sofa-r3ivri3yzkystmdc
- type: blocks
  target: sofa-yw3b7mav3uh3f7rn
attachments: []
---

Orphaned branch `sofa/task-sofa-80d1015579d4238bb73f261e7f4c3b4c` (commits ahead of `main`, no tracker record).

Branch subject: "Add sofa report all-time core and CLI".

Reconstructed intent: `build()`/`render()` reading the ledger read-only, plus a `report` subparser. `sofa report` exists on `main` now; check whether this branch is already covered.

Verify against the current `main` before implementing; the branch may already be superseded (parts of this work landed during the ottoman/test-pass changes). Reuse or close the issue after that check.
