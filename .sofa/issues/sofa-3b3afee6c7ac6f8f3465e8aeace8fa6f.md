---
schema: 1
id: sofa-3b3afee6c7ac6f8f3465e8aeace8fa6f
title: 'Acceptance: c4-progress-zero-counted'
type: chore
created: '2026-12-15T11:18:25Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-3b3afee6c7ac6f8f3465e8aeace8fa6f
links: []
attachments: []
---

{"artifact":"tests/sofa/test_report.py (new test, e.g. ReportTests.test_a_failed_run_stopped_at_progress_zero_is_counted_as_waste)","check":"runs rows (failed,0),(done,1) only; call report._ledger","expected":"runs.failed==1 \u2014 inverted filter cannot pass","id":"c4-progress-zero-counted","kind":"executable"}
