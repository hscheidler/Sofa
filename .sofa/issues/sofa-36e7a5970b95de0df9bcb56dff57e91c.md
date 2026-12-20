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
- type: blocks
  target: sofa-hn3n2as7cxaa7npv
attachments: []
---

Repair sensor import Coordinator->Controller; keep assertions. Extend runner loop over ordered eligible routes: on NotDispatched continue to next route, defer only after last. At controller.py:648 defer only when no eligible alternate; never silently wait on routed model. Selection uses approved aliases/inventory, verifier independence, per-model/provider concurrency and daily caps. Run records chosen model and cost. Gateway router_settings fallbacks stay empty.
