---
schema: 1
id: sofa-uv3jszbbnzwnccie
title: 'File its own runner item: collect the inventory with the same interpreter
  and…'
type: chore
created: '2026-12-14T12:16:22Z'
author: sofa
source: null
external_ref: sofa:review-finding:bac28db9c3c1d0219998d9a2cf2824c2f2c41d0a93a3d1bad33b24c1c8183eb2
links:
- type: discovered-from
  target: sofa-e796460b9adb1da65eb9f47211cc2bc2
- type: duplicates
  target: sofa-5r2ergzivpubhjc6
attachments: []
---

Independently found by the review of sofa-e796460b9adb1da65eb9f47211cc2bc2 and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: runner test-inventory collection (input artifact of this review, covering tests/** discovery)
scenario: A reviewer or verify-done turn reads the supplied test inventory before judging coverage and sees unittest.loader._FailedTest placeholders for modules that load and pass in the executed suite, including tests.sofa.test_implement whose named cases the guard proofs executed under mutations.
expected: The inventory lists what the executed discovery actually collects; a module that imports and runs green is never recorded as a loader-failure placeholder.
observed: Inventory carries unittest.loader._FailedTest.tests.sofa.test_implement and ~30 peer modules while checks.unit-tests reports counts {passed:546,total:546} exit 0; a _FailedTest case fails when run, so the executed run cannot have contained these entries — the inventory was gathered in a context that differs from the executed suite.
evidence: Supplied test_inventory entries vs checks.unit-tests counts (546/546, exit 0) and guard_proofs referencing tests.sofa.test_implement.GuardPendingTests cases with proof=pass.
suggested fix: File its own runner item: collect the inventory with the same interpreter and command as the executed suite (PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py') or reconcile it against the executed counts, so a loadable module is never emitted as a unittest.loader._FailedTest placeholder.
