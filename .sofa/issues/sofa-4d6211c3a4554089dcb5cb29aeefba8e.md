---
schema: 1
id: sofa-4d6211c3a4554089dcb5cb29aeefba8e
title: 'Stop blaming an item for a model-route refusal: hold the route, not the item,
  at the deferral cap'
type: task
created: '2026-12-13T23:25:01Z'
author: sofa
source: null
external_ref: sofa:task:sofa-4d6211c3a4554089dcb5cb29aeefba8e
links:
- type: discovered-from
  target: sofa-jntlntozpo5bjbyq
- type: validates
  target: sofa-3a73fdae3cb3c1037518d0e6c4f51664
- type: validates
  target: sofa-44a7ee8281a4455a20dd79495a99eda1
attachments: []
---

Route-health deferrals must not consume an item's deferral budget.
- controller.py:404-412 counts every deferral into sofa:deferred:<step>:N and sets HOLD at MAX_DEFERRALS (controller.py:36 = 6).
- A RouteUnroutable (task above) is a model/route fault: do not increment the item counter. Mark the route unavailable in self.unavailable and emit activity("model.route_unavailable", model=..., reason=...).
- Keep 429/5xx/budget refusals counting as today, so a genuinely broken item still ends at HOLD.
- Cost: one isinstance branch on the existing deferral path; no extra writes to the store on route faults.
