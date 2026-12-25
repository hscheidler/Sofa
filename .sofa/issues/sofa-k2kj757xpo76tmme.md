---
schema: 1
id: sofa-k2kj757xpo76tmme
title: Replace exact SQLite error-message equality with contract assertions and a
  build-independent fixture
type: chore
created: '2026-12-24T06:27:19Z'
author: sofa
source: null
external_ref: sofa:quality-review:7511e6d591f02d4c584eaf09e992bc9c
links:
- type: duplicates
  target: sofa-ook3rydx3kxtfjdd
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component ledger · component level
Location: tests/sofa/test_report_corrupt_ledger.py:CorruptLedgerTests.test_ledger_raises_on_corrupt_bytes
Observed: The test asserts a build-specific message text in a protected, non-editable file.
Expected: Assert only the contract: type is sqlite3.DatabaseError and the reader does not swallow it; do not pin the exact message string, or pin a stable predicate (e.g. 'database' in message.lower()).
Evidence: Two cases assert `self.assertEqual(str(raised.exception), "file is not a database")`; the fixture is a hand-crafted header b"SQLite format 3\x00" + b"\xff"*84 whose parser verdict depends on the SQLite build.
Suggested change: Relax the two message-equality assertions to a type + non-swallow contract check, keeping the bytes-unchanged and dashboard-degrades assertions as they are.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: unittest tests/sofa/test_report_corrupt_ledger.py
Affected paths: tests/sofa/test_report_corrupt_ledger.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

tests/sofa/test_report_corrupt_ledger.py pins str(exc) == 'file is not a database'. That string is SQLite-version/build dependent, so an unrelated SQLite bump breaks a protected test (the module header states the implementing step may not edit it).
Finding key: corrupt-ledger-exact-sqlite-message
