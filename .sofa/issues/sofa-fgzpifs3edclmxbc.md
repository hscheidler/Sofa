---
schema: 1
id: sofa-fgzpifs3edclmxbc
title: 'File a dedicated item: capture the import error (run discovery verbosely or…'
type: chore
created: '2026-12-15T11:26:54Z'
author: sofa
source: null
external_ref: sofa:review-finding:b550d32dd814d858f9dceedefdd4bbdc6854cd80a9025d74af62bba0bff2bd87
links:
- type: discovered-from
  target: sofa-f2fc63d444d9b268d0b7fed54f9c5084
- type: duplicates
  target: sofa-ma4ygejib4nl7f2i
attachments: []
---

Independently found by the review of sofa-f2fc63d444d9b268d0b7fed54f9c5084 (pull request #193) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_promote.py (discovery records unittest.loader._FailedTest.tests.sofa.test_promote in baseline and head; the same _FailedTest pattern affects many modules: test_implement, test_decisions, test_delivery, test_runner, ...).
scenario: Any future change to the promote surface needs a runtime harness; discovery cannot load the module, so its cases never collect or run.
expected: tests/sofa/test_promote.py collects, and its runtime harness exercises Promoter paths including open_gate.
observed: The module fails to load in both the baseline (864/864) and head (867/867) inventories; the cause of the import failure is not supplied.
evidence: Runner test inventory (identical _FailedTest entries in baseline and head); implementer diagnostics: 'inventory loader failures are pre-existing, identical in baseline; not a new diagnostic'.
suggested fix: File a dedicated item: capture the import error (run discovery verbosely or import the module directly), repair the loader failure, and let the restored harness carry runtime promote coverage; it is the alternative or prerequisite to F1's focused new test.
