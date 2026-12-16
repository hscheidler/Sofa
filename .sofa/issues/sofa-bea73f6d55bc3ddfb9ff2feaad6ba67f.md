---
schema: 1
id: sofa-bea73f6d55bc3ddfb9ff2feaad6ba67f
title: offers reason names parked/held prerequisite
type: task
created: '2026-12-15T07:26:03Z'
author: sofa
source: null
external_ref: sofa:task:sofa-bea73f6d55bc3ddfb9ff2feaad6ba67f
links:
- type: parent-child
  target: sofa-edf7zkyz3e3l2dsz
- type: validates
  target: sofa-e0a7994f2fef58689a5d4ab4015cdbdc
- type: blocks
  target: sofa-b50e4fac0c855209af81230f53cb2326
attachments: []
---

decisions.offers (src/sofa/decisions.py:199-203) reason for a blocked ready-for-implementation dependent cites prerequisite id plus park_reason or 'held' via T1 shared helper, instead of a bare sorted id list. Blocker entry shape unchanged ({item, reason}). Append test to tests/sofa/test_stalled_dependents.py asserting reason names prerequisite id and park_reason (or 'held').
