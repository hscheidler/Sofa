---
schema: 1
id: sofa-cfc62a768ddf0ed9ae123fdfe392d025
title: 'Acceptance: c1'
type: chore
created: '2026-12-15T18:26:16Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-cfc62a768ddf0ed9ae123fdfe392d025
links: []
attachments: []
---

{"artifact":"tests/sofa/test_implement.py","check":"Inject a log callable into Worker (as Worker(...) positions log today at :383) that records calls; force test_inventory's subprocess to raise OSError and assert one record names the collector and the failure class.","expected":"One log record from test_inventory with event naming the collector and 'OSError', plus the tree path; return stays [].","id":"c1","kind":"executable"}
