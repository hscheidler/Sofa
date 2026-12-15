---
schema: 1
id: sofa-pwxavnpwkbmhlbfz
title: 'As its own work item, never part of this PR: collect the inventory in the
  same…'
type: chore
created: '2026-12-14T06:13:34Z'
author: sofa
source: null
external_ref: sofa:review-finding:5bfdc5c5f41c6f24174d122425fbd7d49a9f09ef179b3a608ec440e5583f8dbc
links:
- type: discovered-from
  target: sofa-fc225d065e1aeae275dc5a6dc10111a4
- type: duplicates
  target: sofa-5r2ergzivpubhjc6
attachments: []
---

Independently found by the review of sofa-fc225d065e1aeae275dc5a6dc10111a4 (pull request #126) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: runner test inventory artifact (rows unittest.loader._FailedTest.tests.sofa.test_delivery, tests.sofa.test_recovery, tests.sofa.test_implement and ~30 sibling sofa modules)
scenario: A reviewer or runner consumes the supplied test inventory to judge which cases are collected and pinned, while the executed suite (643/643) and the executed guard proofs prove those same modules' cases collected and passed.
expected: Inventory rows reflect the executed suite environment: tests.sofa.test_delivery and the other listed sofa modules appear as collected cases matching the 643/643 run.
observed: The inventory lists tests.sofa.test_delivery - the very module this change edits - and ~30 other sofa modules as unittest.loader._FailedTest import failures, while the same module's cases pass 643/643 and are cited by executed guard mutations.
evidence: Supplied test_inventory rows 'unittest.loader._FailedTest.tests.sofa.test_delivery' and siblings; checks.unit-tests counts {passed:643,total:643} exit 0; guard_proofs reference cases inside tests.sofa.test_delivery (DeliveryCorrectionPolicy, CandidateEvidence) as executed.
suggested fix: As its own work item, never part of this PR: collect the inventory in the same environment as the executed suite (PYTHONPATH=src discover), capture the import traceback for tests.sofa.test_delivery, and fail loudly or reconcile _FailedTest rows against executed counts. Deciding check: reproduce the inventory collection and identify the failing import.
