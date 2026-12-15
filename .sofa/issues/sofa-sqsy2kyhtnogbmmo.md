---
schema: 1
id: sofa-sqsy2kyhtnogbmmo
title: 'File a separate operations item (never part of this pull request): collect
  the…'
type: chore
created: '2026-12-14T02:42:30Z'
author: sofa
source: null
external_ref: sofa:review-finding:ac3bc2106de8e02c47e1ab892879c8f98b291eb9e1a595b4a9b5c16af746db9b
links:
- type: discovered-from
  target: sofa-4b4f1436976a9eddcb0c4566d9fda6c9
- type: blocks
  target: sofa-2fmeysdikpcjcvxg
- type: duplicates
  target: sofa-uv3jszbbnzwnccie
attachments: []
---

Independently found by the review of sofa-4b4f1436976a9eddcb0c4566d9fda6c9 (pull request #118) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: test inventory collection step (supplied test_inventory: unittest.loader._FailedTest.tests.sofa.test_runner, unittest.loader._FailedTest.tests.sofa.test_profile, and ~50 further modules listed the same way)
scenario: A reviewer or verify step consults the test inventory to confirm a guard case exists and ran — here the four ScopeCheckBundleGuard cases in tests/sofa/test_runner.py and the C3 profile cases in tests/sofa/test_profile.py.
expected: The inventory lists the collected test cases of the suite as they ran in the executed unit-tests check.
observed: The inventory lists whole existing modules as unittest.loader._FailedTest entries (import failed at collection time), so per-case membership for tests/sofa/test_runner.py and tests/sofa/test_profile.py cannot be confirmed from the inventory; the executed run (PYTHONPATH=src python -m unittest discover -s tests -t .) passed 645/645 including those modules, so the executed check result is the deciding evidence and this PR's criteria are verified.
evidence: Supplied test_inventory contains unittest.loader._FailedTest.tests.sofa.test_runner and .tests.sofa.test_profile among ~50 such entries; supplied unit-tests check: 645 passed of 645, exit 0, command 'PYTHONPATH=src python -m unittest discover -s tests -t . -p test_*.py'; the implementer retrospective names the same mismatch and asks for inventory collection with PYTHONPATH=src.
suggested fix: File a separate operations item (never part of this pull request): collect the test inventory with the same environment as the suite run (PYTHONPATH=src, same discovery command), so every module resolves and the inventory lists real cases instead of loader._FailedTest placeholders.
