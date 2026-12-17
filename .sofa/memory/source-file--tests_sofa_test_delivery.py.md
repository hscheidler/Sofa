---
schema: 1
key: source-file--tests_sofa_test_delivery.py
created: '2026-12-17T08:43:40Z'
expires: null
status: active
source:
- sofa-e6cc20a85c55614802784bb9417fbceb
links: []
supersedes: []
---

{"created": "2026-12-17T08:43:40Z", "evidence": "Implement diff 480e91e0..d3a50cfa contains no src/sofa/delivery.py hunk; criterion C11 (checklist) states 'No test pins approval in tests/sofa/test_delivery.py (gap)'; verification records C11 pass with the gap explicitly carried.", "expected": "A delivery-side guard test pins that the merge path honors approval gates / before_merge: human-gate, so weakening the enforcement fails a named case.", "id": "delivery-approval-gate-enforcement-unpinned", "location": "tests/sofa/test_delivery.py", "observed": "No such pin exists in tests/sofa/test_delivery.py; the gap is recorded in criterion C11's expected text and delivery.py is unchanged in this diff, so the gap already exists on main and is not caused by this change.", "path": "tests/sofa/test_delivery.py", "revision": "480e91e0c1105c21142457066889273730676a75", "scenario": "A future edit to delivery's merge-approval handling that stops honoring a profile's approval_gates (or the before_merge human-gate pin) would pass the suite, because no test in tests/sofa/test_delivery.py pins approval enforcement; this change only declares the gates on the spec profile and leaves delivery.py untouched.", "severity": "minor", "source": "sofa-e6cc20a85c55614802784bb9417fbceb"}
