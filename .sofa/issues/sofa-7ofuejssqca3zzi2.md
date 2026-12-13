---
schema: 1
id: sofa-7ofuejssqca3zzi2
title: File an item to record the inventory's collection provenance (revision,…
type: chore
created: '2026-12-13T06:35:05Z'
author: sofa
source: null
external_ref: sofa:review-finding:f8512c1a538d8826b723491957aa2fdbe06c92e3b6e548227a2eecc0226416ed
links:
- type: discovered-from
  target: sofa-e796460b9adb1da65eb9f47211cc2bc2
- type: blocks
  target: sofa-yyblke3xyz3tgmpy
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
attachments: []
---

Independently found by the review of sofa-e796460b9adb1da65eb9f47211cc2bc2 (pull request #80) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: Task sofa-e796460b9adb1da65eb9f47211cc2bc2 supplied test_inventory, entry unittest.loader._FailedTest.tests.sofa.test_implement (inventory generator for tests/sofa/test_implement.py); outside the diff
scenario: A reviewer or verifier maps a change's scenarios onto the supplied test inventory for the candidate revision; the inventory claims tests/sofa/test_implement.py fails collection and omits cases that exist at head, while the executed suite passes them.
expected: The inventory for the reviewed head lists the module's collected cases, including PermittedFilesTests.test_protect_tests_context_carries_permitted_files and test_the_protect_tests_contract_states_the_permitted_set, and agrees with the executed discovery suite.
observed: Inventory lists tests.sofa.test_implement as a failed loader and omits both new cases; the executed suite is 543/543 green at head and the C4/C5 mutation proofs executed cases from that same module; the verify step had to reconcile the conflict by hand and flag it in its handover.
evidence: Supplied test_inventory entry vs checks unit-tests {passed 543, total 543, exit 0}; guard_proofs cases tests.sofa.test_implement.GuardPendingTests.* with proof=pass; diff adds PermittedFilesTests at tests/sofa/test_implement.py:654-693.
suggested fix: File an item to record the inventory's collection provenance (revision, command, PYTHONPATH) and regenerate it per candidate revision; investigate why tests/sofa/test_implement.py is listed as unittest.loader._FailedTest while the discovery suite imports it cleanly.
