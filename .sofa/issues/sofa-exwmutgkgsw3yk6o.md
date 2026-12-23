---
schema: 1
id: sofa-exwmutgkgsw3yk6o
title: 'New work item: diagnose why the runner''s inventory collection environment…'
type: chore
created: '2026-12-15T18:35:20Z'
author: sofa
source: null
external_ref: sofa:review-finding:23aac22821d739b8faff11815f3bf327dd8a4e75c6eba8db51b2e1bcd5af79ec
links:
- type: discovered-from
  target: sofa-3fc4b8e930a02367d78fb73b364f1c78
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
- type: blocks
  target: sofa-zstw6xkimbxbl7jb
attachments: []
---

Independently found by the review of sofa-3fc4b8e930a02367d78fb73b364f1c78 (pull request #254) and filed rather than fixed there.

severity: major
attribution: pre-existing-unrelated
location: runner test_inventory collection environment (artifact supplied as test_inventory at head 9bd13c5); collector body src/sofa/implement.py:881-899 is asserted correct by C2 and is not the accused surface
scenario: none
expected: The runner's collected test inventory mirrors the executed suite: every module that the full suite (1042/1042, exit 0) imports and passes appears as its collected case ids, with no unittest.loader._FailedTest placeholders
observed: Inventory subprocess output lists dozens of passing modules as unittest.loader._FailedTest placeholders, including the module under guard, tests.sofa.test_promote, tests.sofa.test_implement and tests.sofa.test_storage; the same revision's full unfiltered suite passes those modules
evidence: Input artifact test_inventory at head 9bd13c5 lists unittest.loader._FailedTest.tests.sofa.test_promote, unittest.loader._FailedTest.tests.sofa.test_implement, unittest.loader._FailedTest.tests.sofa.test_inventory_collection_guard and ~47 more, while the executed checks at the same revision show unit-tests exit 0 with 1042/1042 passed (baseline 1040/1040), which is impossible if those modules failed to import in the suite environment; the pattern spans ~50 modules untouched by this diff (one new test file), so the change did not cause it
suggested fix: New work item: diagnose why the runner's inventory collection environment yields import failures the suite environment does not (compare the env/cwd of the inventory subprocess against the PYTHONPATH=src suite invocation of the same Worker.test_inventory at the same revision), then fix the collection env so the inventory can again serve as review evidence
