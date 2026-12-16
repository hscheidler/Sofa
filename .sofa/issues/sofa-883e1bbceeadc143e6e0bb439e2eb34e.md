---
schema: 1
id: sofa-883e1bbceeadc143e6e0bb439e2eb34e
title: 'Acceptance: C1'
type: chore
created: '2026-12-15T14:15:33Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-883e1bbceeadc143e6e0bb439e2eb34e
links: []
attachments: []
---

{"artifact":"tests/sofa/test_route_parallel_caps_guard.py","check":"PYTHONPATH=src python -m unittest tests.sofa.test_route_parallel_caps_guard -v","expected":"both cases pass: gateway_rows -> None and gateway_rows -> 5 make route_parallel_caps() return {}, no TypeError","id":"C1","kind":"executable"}
