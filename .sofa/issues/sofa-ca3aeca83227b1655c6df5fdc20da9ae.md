---
schema: 1
id: sofa-ca3aeca83227b1655c6df5fdc20da9ae
title: Make tick reconcile closed and advanced waiters
type: task
created: '2026-12-14T11:42:37Z'
author: sofa
source: null
external_ref: sofa:task:sofa-ca3aeca83227b1655c6df5fdc20da9ae
links:
- type: parent-child
  target: sofa-vntrm7d4l6cqgln4
- type: validates
  target: sofa-7d915c64a4007da651e7ac7b6a917421
- type: validates
  target: sofa-9692e63ac53def116ed3bf9fea06096f
- type: validates
  target: sofa-27d12429a308e9a1b2483239c918aeb0
- type: validates
  target: sofa-2aa969b6a3d9fee8cf73994ad86eeb4a
- type: blocks
  target: sofa-73faea7ea9fb2a7a1c8f299f61d834f1
- type: blocks
  target: sofa-tmcufuuyaliav4zj
- type: blocks
  target: sofa-bjzvnl77zpmipksf
attachments: []
---

Extend `tick` (decisions.py:107). Its scan `rows(store, "--label", "sofa:waiting")` already passes `status=None` (planning.py:136) so closed waiters are returned; keep the scan, add a branch before the deadline check: if `item["status"] == "closed"` or `item["metadata"]["sofa"].get("next_step") != "human-gate"` -> `supersede_decision(..., reason="waiter closed"|"waiter left human-gate")`; otherwise keep deadline logic (decisions.py:113-115) unchanged. `tick` runs every refill cycle (decisions.py:267) and from CLI/experiment (decisions.py:317, experiment.py:313), so it is the boot repair. Invariant after task: no `sofa:waiting` label and no open native gate survives a tick on a closed or advanced waiter; a live, non-overdue human-gate item keeps its gate and label; `store.ready()` returns the advanced waiter.
