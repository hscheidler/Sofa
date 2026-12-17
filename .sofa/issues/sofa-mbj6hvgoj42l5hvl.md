---
schema: 1
id: sofa-mbj6hvgoj42l5hvl
title: 'File as its own work item: re-run the inventory pass with the suite''s…'
type: chore
created: '2026-12-15T07:56:57Z'
author: sofa
source: null
external_ref: sofa:review-finding:e9a092935bcc579986f0d58f1f6e4a19cb2e10f8c9222e5e563c5cf49188bb83
links:
- type: discovered-from
  target: sofa-de8707b4483687dfe6a5def70656710d
- type: duplicates
  target: sofa-j6cd6cvc3o7lxtpl
attachments: []
---

Independently found by the review of sofa-de8707b4483687dfe6a5def70656710d (pull request #161) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: runner test-inventory pass (input field test_inventory) — e.g. entries unittest.loader._FailedTest.tests.sofa.test_gateway_admin and unittest.loader._FailedTest.tests.sofa.test_model_timing
scenario: The runner's test-inventory pass records unittest.loader._FailedTest for roughly forty modules (test_gateway_admin, test_model_timing, test_gateway_context, test_runner, test_recovery, several test_controller_* and others) that the executed unit-tests command (PYTHONPATH=src python -m unittest discover) imports and passes in the same revision; any verification that cross-checks criterion cases against the inventory instead of the executed suite sees false collection failures.
expected: The inventory pass and the executed suite resolve imports in the same environment, so a module that runs green in the suite is listed by its real test cases in the inventory.
observed: The supplied inventory lists those modules as _FailedTest placeholders while the runner-executed suite passes 769/769 including the new case in tests.sofa.test_gateway_admin, and the C6 mutation proof ran that exact case id successfully. The diff (a YAML map plus one test method) cannot change import behavior, so the mismatch is not caused by this change; frequency across runs is not established from a single observation.
evidence: Supplied test_inventory entries (unittest.loader._FailedTest.tests.sofa.test_gateway_admin, unittest.loader._FailedTest.tests.sofa.test_model_timing, and dozens more); runner_executed record 'unit-tests: 769/769, exit 0' at head b87e8ae4; guard_proofs C6 case id under tests.sofa.test_gateway_admin with proof pass.
suggested fix: File as its own work item: re-run the inventory pass with the suite's environment (PYTHONPATH=src, same interpreter) and diff the module list; if the _FailedTest entries persist, inspect one failing module's import (tests/sofa/test_gateway_admin) for the missing dependency or path and fix the inventory pass env. Must not hold this pull request.
