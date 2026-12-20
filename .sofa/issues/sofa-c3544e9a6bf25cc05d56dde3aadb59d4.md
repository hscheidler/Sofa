---
schema: 1
id: sofa-c3544e9a6bf25cc05d56dde3aadb59d4
title: Add test_continue for accepted correction
type: task
created: '2026-12-13T16:25:34Z'
author: sofa
source: null
external_ref: sofa:task:sofa-c3544e9a6bf25cc05d56dde3aadb59d4
links:
- type: parent-child
  target: sofa-uh3vxtyyq5xnbsax
- type: blocks
  target: sofa-fc225d065e1aeae275dc5a6dc10111a4
attachments: []
---

In tests/sofa/test_delivery.py add CorrectionBranches.test_continue using the helper from task-1: worker.correct(task(2), 'implement', 'wrong'); assert next_step 'implement', delivery round 1, route 'implementation' (step not urgent), history length 1, store.update without an add label, and exactly one row in the ledger corrections table. Covers src/sofa/delivery.py:359-367 and the accepted path of src/diwan/__init__.py:444-451. No production edit.
