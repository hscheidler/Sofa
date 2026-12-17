---
schema: 1
key: source-file--src_sofa_delivery.py
created: '2026-12-17T08:43:40Z'
expires: null
status: active
source:
- sofa-e6cc20a85c55614802784bb9417fbceb
links: []
supersedes: []
---

{"created": "2026-12-17T08:43:40Z", "evidence": "C11 expected text at head d3a50cfa; the implement diff contains no delivery.py hunk; the head inventory lists no human-gate-approval case in tests/sofa/test_delivery.py.", "expected": "A registered guard asserting the delivery surface refuses merge until the human-gate answer is recorded for a profile with the pin.", "id": "delivery-before-merge-approval-unpinned", "location": "src/sofa/delivery.py:415-455; tests/sofa/test_delivery.py", "observed": "Criterion C11 verifies the pin text and that delivery.py is unchanged from base 480e91e0, and records the gap explicitly: no test pins approval in tests/sofa/test_delivery.py.", "path": "src/sofa/delivery.py", "revision": "480e91e0c1105c21142457066889273730676a75", "scenario": "A regression in the unchanged delivery surface merges a change whose validate-and-merge process pins before_merge: human-gate without an answered human gate; the suite stays green because no test pins that approval is required.", "severity": "minor", "source": "sofa-e6cc20a85c55614802784bb9417fbceb"}
