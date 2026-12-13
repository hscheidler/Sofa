---
schema: 1
id: sofa-d698ddfd754fd9fbb6576e70abd5b545
title: 'Acceptance: c12-guard-transient'
type: chore
created: '2026-12-12T23:51:25Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-d698ddfd754fd9fbb6576e70abd5b545
links: []
attachments: []
---

{"artifact":"tests/sofa/test_failure_classifier.py (must stay green)","check":"PYTHONPATH=src python -m unittest tests.sofa.test_failure_classifier (existing, src/sofa/failure.py:57 unchanged)","expected":"green before and after; classify contract unchanged","id":"c12-guard-transient","kind":"executable"}
