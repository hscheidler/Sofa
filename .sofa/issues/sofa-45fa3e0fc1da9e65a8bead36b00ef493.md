---
schema: 1
id: sofa-45fa3e0fc1da9e65a8bead36b00ef493
title: Assert deployments route carries zero classifier rates
type: task
created: '2026-12-17T01:53:54Z'
author: sofa
source: null
external_ref: sofa:task:sofa-45fa3e0fc1da9e65a8bead36b00ef493
links:
- type: discovered-from
  target: sofa-dcyzyc37shzmlnr4
- type: validates
  target: sofa-1d28d59c1e44cfc4a029481a9633149b
- type: validates
  target: sofa-6280e6813a99d2f203c6d4a99c8072d5
attachments: []
---

Location src/sofa/project_planner.py:208-215.
Add helper rebased_route(op, base, model, deployment) used by both branches.
Before return: assert op.get('classifier_input_usd_per_token', 0) == 0 and op.get('classifier_output_usd_per_token', 0) == 0, 'free route carries nonzero classifier rate'.
Cost: two dict gets per rebase call, offline, no I/O.
Shows: deployments route authored with metered classifier rates fails at plan() not at settle.
Caveat: assertion catches config error; it does not fail on the observed missing-rebase gap, because that gap is zero-valued under the same convention.
