---
schema: 1
id: sofa-2f2b126dbb2ba9e3c60ab8d1c8c1083c
title: Add merge-conflict delivery contract and step keys
type: task
created: '2026-12-13T12:49:29Z'
author: sofa
source: null
external_ref: sofa:task:sofa-2f2b126dbb2ba9e3c60ab8d1c8c1083c
links:
- type: parent-child
  target: sofa-n5nedv3sm6ddlu6l
- type: validates
  target: sofa-536817059cd3437fed6baac2cc9c4d5a
- type: blocks
  target: sofa-ogm7vwxapk2couj6
attachments: []
---

Add `merge-conflict` to DELIVERY_CONTRACTS (src/sofa/delivery.py:24) requiring {outcome: resolved|unresolvable, edits, reason} plus EDIT rule; add STEP_KEYS entry (src/sofa/implement.py:45). freeze_delivery then emits its bundle (delivery.py:63-74). Add unittest in tests/sofa/test_delivery.py or test_planning.py proving contract present and profile step contract lookup resolves. No promote.py edit. Afterwards: `test_every_model_step_has_a_contract` shape holds, unrelated steps untouched.
