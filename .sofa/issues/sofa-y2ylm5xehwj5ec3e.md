---
schema: 1
id: sofa-y2ylm5xehwj5ec3e
title: 'File a separate work item: run the test-inventory sweep under the same…'
type: chore
created: '2026-12-14T01:05:40Z'
author: sofa
source: null
external_ref: sofa:review-finding:37d8ad6180a8207c4a275d680efd106dcf9bbdc325976357b38b76fbb518bcd7
links:
- type: discovered-from
  target: sofa-bea6c7825498d4cad751ba5a55cdf095
- type: duplicates
  target: sofa-5r2ergzivpubhjc6
attachments: []
---

Independently found by the review of sofa-bea6c7825498d4cad751ba5a55cdf095 (pull request #115) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: test inventory sweep collection (tests.sofa.* modules), e.g. tests.sofa.test_profile recorded as unittest.loader._FailedTest.tests.sofa.test_profile
scenario: A review or mutation-proof step relies on the supplied test inventory to reason about per-module coverage, including tests/sofa/test_profile.py where the c8 guard lives, and modules such as tests.sofa.test_promote, tests.sofa.test_runner and the tests.sofa.test_controller_* set.
expected: The inventory sweep collects the same module set the executed unfiltered suite collects, so inventory-based evidence is available for every module the suite runs.
observed: The sweep reports roughly 30 modules as unittest.loader._FailedTest import failures, including tests.sofa.test_profile itself, while the executed head suite imports and passes the same modules (629/629, failures []). Sweep conditions therefore differ from the suite environment, and the pattern spans unrelated modules, so it predates this change and is not caused by it.
evidence: test_inventory in the review input lists the unittest.loader._FailedTest entries including tests.sofa.test_profile; the recorded head check 'unit-tests' (PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py') passed 629/629 with failures []; the verifier handover recorded the same mismatch and adjudicated on the executed suite.
suggested fix: File a separate work item: run the test-inventory sweep under the same environment as the executed suite check (same PYTHONPATH and import conditions) or record why each failing module fails import, so sweep-based evidence covers modules like tests.sofa.test_profile; verify by re-running the sweep and confirming zero _FailedTest entries for modules the suite collects.
