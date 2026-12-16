---
schema: 1
id: sofa-xq4tjjuk5faankg4
title: Collect the test inventory with PYTHONPATH=src (the suite's setup), or make
  the…
type: chore
created: '2026-12-14T02:42:34Z'
author: sofa
source: null
external_ref: sofa:review-finding:1127056e9cde54e8e1a7bbdd2955ee196e78f601204d31e41f4becbfc43bd0bf
links:
- type: discovered-from
  target: sofa-4b4f1436976a9eddcb0c4566d9fda6c9
- type: blocks
  target: sofa-rv5c54wthxperrny
- type: duplicates
  target: sofa-5r2ergzivpubhjc6
attachments: []
---

Independently found by the review of sofa-4b4f1436976a9eddcb0c4566d9fda6c9 (pull request #118) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: runner test-inventory collection; supplied test_inventory lists ~50 pre-existing modules (incl. tests/sofa/test_runner.py and tests/sofa/test_profile.py) as unittest.loader._FailedTest
scenario: A reviewer or verifier consults the per-case test inventory for a module touched by a change; the module fails to import during inventory collection, so the inventory names a loader._FailedTest placeholder instead of the module's cases.
expected: The inventory is collected under the same interpreter setup as the executed suite (PYTHONPATH=src) so every declared test module resolves and per-case membership is confirmable; an unresolvable module is reported with its import error, not a bare placeholder.
observed: The inventory marks ~50 existing modules as unittest.loader._FailedTest, so per-case membership for tests/sofa/test_runner.py cannot be confirmed from the inventory; only the executed full-suite result (645/645 exit 0, delta 641→645 = the 4 added guard cases) establishes the cases ran.
evidence: Supplied test_inventory for this task lists loader._FailedTest for ~50 modules untouched by this diff; executed unit-tests check 645/645 exit 0; the implementer's retrospective records the same friction (inventory collected without the suite's import path).
suggested fix: Collect the test inventory with PYTHONPATH=src (the suite's setup), or make the collector name each module's import error instead of emitting a bare _FailedTest; re-collect and confirm tests/sofa/test_runner.py and tests/sofa/test_profile.py resolve to real cases.
