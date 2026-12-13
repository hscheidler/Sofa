---
schema: 1
id: sofa-36e7a5970b95de0df9bcb56dff57e91c
title: Implement alternate-model dispatch on provider refusal
type: task
created: '2026-12-13T06:43:20Z'
author: sofa
source: null
external_ref: sofa:task:sofa-36e7a5970b95de0df9bcb56dff57e91c
links:
- type: parent-child
  target: sofa-o4xkfuwwyu2tzogf
- type: validates
  target: sofa-f455983145815b32b483f5f7eaaffb7f
- type: validates
  target: sofa-b5e5b6cc37045d20ea64e412ccea8074
- type: validates
  target: sofa-8a44b602652b5e243575ef278bf1573e
- type: blocks
  target: sofa-hn3n2as7cxaa7npv
attachments: []
---

Repair sensor import Coordinator->Controller; keep assertions. Extend runner loop over ordered eligible routes: on NotDispatched continue to next route, defer only after last. At controller.py:648 defer only when no eligible alternate; never silently wait on routed model. Selection uses approved aliases/inventory, verifier independence, per-model/provider concurrency and daily caps. Run records chosen model and cost. Gateway router_settings fallbacks stay empty.
