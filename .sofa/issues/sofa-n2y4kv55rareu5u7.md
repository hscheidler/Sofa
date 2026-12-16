---
schema: 1
id: sofa-n2y4kv55rareu5u7
title: 'File a runner item: collect the test inventory in the executed suite''s…'
type: chore
created: '2026-12-15T07:22:53Z'
author: sofa
source: null
external_ref: sofa:review-finding:4745a4bfb69069de79f5ecfb8b58309f7e70c736f157ef579dcd452ab00278ef
links:
- type: discovered-from
  target: sofa-f7e9b2ab802d64b9a53a2c4100114dc7
- type: blocks
  target: sofa-fc2ubebecc2ehc54
- type: duplicates
  target: sofa-j6cd6cvc3o7lxtpl
attachments: []
---

Independently found by the review of sofa-f7e9b2ab802d64b9a53a2c4100114dc7 (pull request #176) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: Runner test-inventory collection (supplied inventory for this review; e.g. unittest.loader._FailedTest.tests.sofa.test_runner, unittest.loader._FailedTest.tests.sofa.test_implement, and roughly 40 similar entries)
scenario: A verify or review step reads the runner's test inventory to confirm a guard case is collected or to size coverage; some listed modules are import-failure placeholders rather than runnable tests.
expected: The inventory lists runnable test cases; any module that fails to import is recorded as an explicit named collection error.
observed: The supplied inventory mixes real cases with many unittest.loader._FailedTest.<module> entries, while the executed suite reports 862/862 passed, 0 failures, exit 0 — so the placeholders cannot be part of the executed green run and the two records disagree.
evidence: Test inventory in this review's input contains the _FailedTest entries; checks record unit-tests 862/862 passed exit 0; the C6 inline note also references a historical 'broken sensor import' baseline, suggesting a recurring collection-environment artifact.
suggested fix: File a runner item: collect the test inventory in the executed suite's environment (PYTHONPATH=src python -m unittest discover ...) and record failed imports as named collection errors instead of unittest.loader._FailedTest placeholders; record the deciding check comparing inventory collection with the suite run.
