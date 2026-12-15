---
schema: 1
id: sofa-d774efsxreeleyef
title: 'First run the deciding check: re-collect the inventory with the executed…'
type: chore
created: '2026-12-13T13:13:00Z'
author: sofa
source: null
external_ref: sofa:review-finding:433729a5f1cb209a483fe194a61c0239ed506bab107cc034cb69ea17ee8d2615
links:
- type: discovered-from
  target: sofa-006a1887f74d9596be2c789af4d77310
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
attachments: []
---

Independently found by the review of sofa-006a1887f74d9596be2c789af4d77310 (pull request #106) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: runner-supplied test_inventory (e.g. unittest.loader._FailedTest.tests.sofa.test_project_config_pair_guard and ~50 sibling _FailedTest entries) vs checks[name=unit-tests].counts 617/617 passed
scenario: Review, classify or coverage decisions consume the supplied test inventory to enumerate the guards that exist and run; they read the t1 pair guard (tests.sofa.test_project_config_pair_guard) and many controller/gateway modules as unittest.loader._FailedTest placeholders while the executed discovery recorded in the same input passed 617/617.
expected: The inventory supplied as evidence reflects the collected test set of the environment the executed checks ran in: every entry maps to a real collected case, or loader failures are reconciled or annotated so they are not read as missing or broken coverage.
observed: The inventory carries unittest.loader._FailedTest entries for many modules (tests.ottoman.test_store, tests.sofa.test_alarm, tests.sofa.test_controller_*, tests.sofa.test_gateway_*, tests.sofa.test_project_config_pair_guard, ...), while checks[name=unit-tests] reports exit 0 with 617/617 passed, and the verification handover states the loader-failure entries predate the change.
evidence: Static reading of the supplied records: test_inventory entries vs checks[name=unit-tests] counts {passed: 617, total: 617} exit 0; verification.handover.assumed line. No inventory re-collection executed by this review.
suggested fix: First run the deciding check: re-collect the inventory with the executed environment (PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py') and diff against the recorded inventory. Then make the inventory collection run in that environment, or reconcile/annotate _FailedTest entries. Filed as its own item; nothing in docs/design/requirements.md or the new guard changes for this.
