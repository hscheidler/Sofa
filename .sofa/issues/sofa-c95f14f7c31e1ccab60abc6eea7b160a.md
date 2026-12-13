---
schema: 1
id: sofa-c95f14f7c31e1ccab60abc6eea7b160a
title: 'Acceptance: c6-retry-due-durable'
type: chore
created: '2026-12-12T23:51:25Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-c95f14f7c31e1ccab60abc6eea7b160a
links: []
attachments: []
---

{"artifact":"tests/sofa/test_controller_tick.py (absent)","check":"tests/sofa/test_controller_tick.py: item with metadata.sofa.retry_due in future is not returned by controller.ready; elapsed retry_due is claimable (src/sofa/controller.py:88-111)","expected":"backoff survives controller restart; no early claim","id":"c6-retry-due-durable","kind":"executable"}
