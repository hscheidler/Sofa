---
schema: 1
id: sofa-57b4edd026ce4a1c21f846122cfefbe9
title: Record locality-only network contract and pin it
type: task
created: '2026-12-13T18:34:22Z'
author: sofa
source: null
external_ref: sofa:task:sofa-57b4edd026ce4a1c21f846122cfefbe9
links:
- type: parent-child
  target: sofa-2xsdg4orugader5w
- type: validates
  target: sofa-82fcbe7d6c82da56134f70ccde3547c2
- type: validates
  target: sofa-dd4383c8e20faf75a9b574eb3812f699
attachments: []
---

Edit docs/design/dashboard-design.md Serving section after :51: state network contract is locality only, server binds 127.0.0.1 and makes no outbound request, a test guard flags an added client call, this is not a product no-exfiltration guarantee. Sentence must literally contain "no outbound". Add "no outbound" to REQUIRED_NEEDLES in tests/sofa/test_dashboard_design_guard.py:9-21. No src/sofa/dashboard.py change. Invariant: test_dashboard_design_guard green with sentence; deleting sentence makes it red.
