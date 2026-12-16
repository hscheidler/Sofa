---
schema: 1
id: sofa-d4e672bffdd1eeddaf459c0e9ea43feb
title: 'Acceptance: C6'
type: chore
created: '2026-12-15T19:02:36Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-d4e672bffdd1eeddaf459c0e9ea43feb
links: []
attachments: []
---

{"artifact":"src/sofa/implement.py:744, 1014, 1053, 1072, 1084, 1565 and sibling Refused catches","check":"read each caller catch; run tests/sofa/test_implement.py plus full suite; confirm no case now expects OSError/SubprocessError directly from Worker.git","expected":"every existing 'except Refused' caller degrades as before; no caller loses a raw-exception branch it relied on","id":"C6","kind":"checklist"}
