---
schema: 1
id: sofa-5a5bcbfa0e44dfd4c88226ea0fdd991f
title: 'Acceptance: c2-no-spam'
type: chore
created: '2026-12-13T13:09:57Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-5a5bcbfa0e44dfd4c88226ea0fdd991f
links: []
attachments: []
---

{"artifact":"tests/sofa/test_controller_ledger_gate.py","check":"Call ledger_gate() twice with the same worker-gone reserved set.","expected":"supervision event emitted once, not once per tick; blocked reason still logged once as today (test_controller_ledger_gate.py:58)","id":"c2-no-spam","kind":"executable"}
