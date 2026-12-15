---
schema: 1
id: sofa-5r2ergzivpubhjc6
title: Pre-existing runner behavior, not caused by this change; filed as its own item…
type: chore
created: '2026-12-14T12:16:27Z'
author: sofa
source: null
external_ref: sofa:review-finding:51cd6f565d53e32f10a1d87a4b70763df4ad963553efdade636e42e3dbcc16bc
links:
- type: discovered-from
  target: sofa-e796460b9adb1da65eb9f47211cc2bc2
attachments: []
---

Independently found by the review of sofa-e796460b9adb1da65eb9f47211cc2bc2 and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: Runner test inventory supplied to this review: unittest.loader._FailedTest placeholder rows for tests.sofa.test_implement and roughly twenty further tests.sofa.* modules (test_runner, test_delivery, test_storage, test_planner, ...)
scenario: A reviewer or downstream step trusts the inventory and concludes modules such as tests.sofa.test_implement failed to import, discounting the suite; or must re-derive trust by reconciliation on every round, as this verification already did.
expected: Inventory rows agree with the executed discovery: every module the unit-tests check collects and passes appears with its real cases, not an import-failure placeholder.
observed: The executed check (PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py') passed 546/546 with exit 0, collecting tests.sofa.test_implement including the new PermittedFilesTests and ModelTurnTests, while the inventory lists that module and many others as unittest.loader._FailedTest rows.
evidence: checks row 'unit-tests': counts passed 546 of total 546, exit 0, versus the supplied test_inventory placeholder rows; the verify-done handover already had to reason the placeholders are a collection-context artifact.
suggested fix: Pre-existing runner behavior, not caused by this change; filed as its own item and never part of this pull request. Run the inventory's discovery in the same environment as the executed checks (PYTHONPATH=src) or reconcile placeholder rows against executed results before handing them to reviews, so the inventory stops contradicting the suite.
