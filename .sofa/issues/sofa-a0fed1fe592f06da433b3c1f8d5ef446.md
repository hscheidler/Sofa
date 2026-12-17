---
schema: 1
id: sofa-a0fed1fe592f06da433b3c1f8d5ef446
title: Record declared and reserved rates on each request
type: task
created: '2026-12-17T01:53:54Z'
author: sofa
source: null
external_ref: sofa:task:sofa-a0fed1fe592f06da433b3c1f8d5ef446
links:
- type: discovered-from
  target: sofa-dcyzyc37shzmlnr4
- type: validates
  target: sofa-149f096cb01f8190c3e6aa848b310586
- type: validates
  target: sofa-41ef3470b433a9c6c1e376e4f0747fa4
attachments: []
---

Location src/diwan/__init__.py begin_request, after worst is computed (~:488).
Add self.event(db, 'request.priced', encode(dict(run=run, model=route['model'], route_input=route['input_usd_per_token'], route_output=route['output_usd_per_token'], max_input=max_input, max_output=max_output, worst=worst, classifier_slot=pin.get('classifier_slot')))).
Cost: one JSON encode and one sqlite insert per provider request; intake volume is bounded by classifier slot cap (src/sofa/runner.py:664).
Shows: a free-route classification request reserved at planner prices is visible at reserve time, not only at settle.
Fold-in: the recorded metric reproduces reproduction gap 3 (no alarm) as a queryable event, without a new alarm consumer.
