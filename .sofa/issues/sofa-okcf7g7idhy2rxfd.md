---
schema: 1
id: sofa-okcf7g7idhy2rxfd
title: 'Make test-inventory collection import-resilient: collect case ids per module…'
type: chore
created: '2026-12-15T07:21:38Z'
author: sofa
source: null
external_ref: sofa:review-finding:c6ad990be76d18a918eaa7b49a5a0bdcc92768a51cf81995067e60c87694df79
links:
- type: discovered-from
  target: sofa-47f35aeb199151639752103425f57bb8
- type: duplicates
  target: sofa-j6cd6cvc3o7lxtpl
attachments: []
---

Independently found by the review of sofa-47f35aeb199151639752103425f57bb8 (pull request #179) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: test-inventory collection (runner inventory pass); placeholder entries in the supplied test_inventory, e.g. 'unittest.loader._FailedTest.tests.sofa.test_implement'
scenario: A verify or review step matches done-criterion artifacts/cases against the test inventory for a module whose import fails during that collection pass (e.g. tests/sofa/test_implement), while the same cases exist and pass in the PYTHONPATH=src suite run.
expected: The inventory lists the collected case ids of the module, or records per-module why collection failed, so case-level matching is possible.
observed: The inventory contains 'unittest.loader._FailedTest.tests.sofa.test_implement' and several other unittest.loader._FailedTest.* placeholders, so those modules contribute no case ids; this review had to take case presence from guard proof details instead.
evidence: The supplied test_inventory lists multiple _FailedTest entries while the runner-reported suite at head 1752a56b passes 863/863 including cases inside tests/sofa/test_implement — cases exist that the inventory does not enumerate.
suggested fix: Make test-inventory collection import-resilient: collect case ids per module and record the import failure alongside the placeholder, so heavy-import modules list their cases instead of unittest.loader._FailedTest entries. Not part of this pull request.
