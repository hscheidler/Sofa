---
schema: 1
id: sofa-e9dcab448e2c4c8a7c83e30c850c79ce
title: Materialize the new cap into litellm.yaml and prove the glm route is served
type: task
created: '2026-12-14T02:17:07Z'
author: sofa
source: null
external_ref: sofa:task:sofa-e9dcab448e2c4c8a7c83e30c850c79ce
links:
- type: parent-child
  target: sofa-jntlntozpo5bjbyq
- type: validates
  target: sofa-c99bab40c1807bfb58834e185df65914
- type: validates
  target: sofa-810c9bacad881ff1b5350efb8862a067
- type: blocks
  target: sofa-157e9fd2824f26611808bdcdd55124c4
- type: blocks
  target: sofa-xoynbpu5gif6lcel
attachments: []
---

Operator action, no source edit. The catalog edit is inert until the running proxy reloads: src/sofa/gateway_admin.py:56-102 builds $SOFA_GATEWAY_HOME/litellm.yaml from the installed catalog only when the gateway is brought up.

Run, from the repo root with the edited catalog installed: `sofa gateway down && sofa gateway up`. Then read $SOFA_GATEWAY_HOME/litellm.yaml glm route and confirm max_price is {prompt: 0.06, completion: 0.12} and rates 5.0e-8/1.0e-7; the stale 0.04/0.08 must be gone. Then issue a request to route z-ai/glm-5.3-flash and inspect the gateway log and the session transcript.

Invariants: only the glm route in litellm.yaml changes; other routes keep their caps; deepseek cap stays 0.05/0.30; no litellm.NotFoundError 'No endpoints found that satisfy the max price' and failed_routing_step 'Filter by Max Price' no longer ends at 0 endpoints.

Rollback: restore the catalog block to 4.0e-8/8.0e-8 with max_price 0.04/0.08 and restart again; no data migration. Human gate applies (risk high).
