---
schema: 1
id: sofa-8dd4bb027aceefece24f6fb8129836c3
title: Pin real diwan settle refusal for usage above booked maximum
type: task
created: '2026-12-16T16:16:11Z'
author: sofa
source: null
external_ref: sofa:task:sofa-8dd4bb027aceefece24f6fb8129836c3
links:
- type: discovered-from
  target: sofa-zt3wz7z5aidgsumc
- type: validates
  target: sofa-53e1bd72b27b2cce3c9fea187d62f1d6
attachments: []
---

Existing overspend containment is pinned only against a RefusingLedger stub (tests/sofa/test_gateway_context.py:495-535). Add a tests/diwan case against the real Ledger so a booking-ratio regression fails in the unit suite, not only on a live refusal. Cost: test-only, no runtime cost. Note for future readers: real settle records the actuals and pauses the pool, it does not leave the request unsettled.
