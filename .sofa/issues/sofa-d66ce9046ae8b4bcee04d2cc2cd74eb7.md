---
schema: 1
id: sofa-d66ce9046ae8b4bcee04d2cc2cd74eb7
title: 'Acceptance: named-case-not-executed-flagged'
type: chore
created: '2026-12-16T18:43:53Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-d66ce9046ae8b4bcee04d2cc2cd74eb7
links: []
attachments: []
---

{"artifact":"tests/sofa/test_suite_execution_record.py","check":"PYTHONPATH=src python -m unittest tests.sofa.test_suite_execution_record.ExecutionRecordTests.test_missing_case_flagged","expected":"criterion naming a case absent from executed ids yields a named gap (not-run/unverifiable reason), not a pass; assert reason names the case","id":"named-case-not-executed-flagged","kind":"executable"}
