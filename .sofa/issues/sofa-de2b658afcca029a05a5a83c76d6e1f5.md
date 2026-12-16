---
schema: 1
id: sofa-de2b658afcca029a05a5a83c76d6e1f5
title: Guard parseable non-object state through reconcile park paths
type: task
created: '2026-12-16T01:06:11Z'
author: sofa
source: null
external_ref: sofa:task:sofa-de2b658afcca029a05a5a83c76d6e1f5
links:
- type: discovered-from
  target: sofa-vizn4k7mse2mshug
- type: validates
  target: sofa-d8151382d7eb516c706e16fa31cfd208
- type: validates
  target: sofa-a2774b400e74d731a74a6c149a34e29b
attachments: []
---

Add guard tests for the shape dimension, red before the `_read` fix from the sibling task. Cover non-object state document (`[]`, `42`, `null`) on duplicate-master and state-id-mismatch park paths, and on orphan-state path where `_park_state`'s isinstance check already reports "unreadable state" (src/ottoman/store.py:696-699). Extend existing tests/ottoman/test_store.py reconcile block or new file; keep each case in throwaway tracker root.
