---
schema: 1
id: sofa-mn3c6lbpvkqlir6b
title: 'File a work item: make the inventory pass record case ids for modules it can…'
type: chore
created: '2026-12-15T07:21:51Z'
author: sofa
source: null
external_ref: sofa:review-finding:fecc130175b4649e6a22276b7e75bcc1a94374d72f9292b30e7d7051b64b14b4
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
location: src/sofa/implement.py Worker.test_inventory (inventory pass; not part of the supplied diff)
scenario: A review or verify step checks criterion or durability coverage against the runner-supplied test inventory for a module whose import is slow or heavy (tests/sofa/test_implement, tests/ottoman/test_store, tests/ottoman/test_atomic_write_fsync).
expected: The inventory names the collected case ids of every module the discovery pattern matches, and reserves loader-failure entries for modules the executed suite also fails to collect.
observed: The inventory lists unittest.loader._FailedTest.tests.ottoman.test_store, unittest.loader._FailedTest.tests.ottoman.test_atomic_write_fsync and unittest.loader._FailedTest.tests.sofa.test_implement as entries, while the executed unfiltered suite at the same head collects and passes their cases (863/863, exit 0; an import failure under discover would have failed the run).
evidence: Runner-supplied test_inventory in this review input contains the three _FailedTest entries; runner-executed checks show unit-tests exit 0, counts 863/863 passed at head 1752a56b and 861/861 at base 6852eca4; the guard proof for C2 confirms the test_implement cases ran under the mutation. Corroborated by the verify-done retrospective ('Inventory collection misses heavy-import modules').
suggested fix: File a work item: make the inventory pass record case ids for modules it can import (bounding per-module import cost) and emit a _FailedTest entry only for modules the executed suite also fails to collect, so inventory-based evidence checks match executed reality.
