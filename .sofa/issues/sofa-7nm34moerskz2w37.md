---
schema: 1
id: sofa-7nm34moerskz2w37
title: Collect the test inventory in the same environment as the executed suite (same…
type: chore
created: '2026-12-14T09:14:53Z'
author: sofa
source: null
external_ref: sofa:review-finding:9addfd8955cb43ef57c386a79eec4f3b975e72293991102fcf92ee17c0a9b9fa
links:
- type: discovered-from
  target: sofa-7e160c0f4121ad2eb3b1d7549c3c75f7
- type: duplicates
  target: sofa-5r2ergzivpubhjc6
attachments: []
---

Independently found by the review of sofa-7e160c0f4121ad2eb3b1d7549c3c75f7 (pull request #134) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: test inventory snapshot (unittest.loader._FailedTest entries, e.g. tests.sofa.test_promote and ~50 further modules) vs the unit-tests check command 'PYTHONPATH=src python -m unittest discover -s tests -t . -p test_*.py'
scenario: A reviewer or guard needs to confirm from the inventory that a named case exists and ran (guard evidence lines cite per-case names); the inventory lists the modules touched and pinned by this task as unittest.loader._FailedTest while the executed suite passes 744/744 including their cases, so per-case confirmation from the inventory is impossible and verdicts must rest on aggregate counts plus mutation proofs.
expected: The inventory lists collected, importable case names for every module the suite can collect; tests.sofa.test_promote and tests.sofa.test_process_check_commands_guard appear collected like the rest of the 744 cases.
observed: Snapshot lists ~50 modules as unittest.loader._FailedTest.*, including both modules pinned by criteria c3 and c8, while checks.unit-tests reports counts {passed: 744, total: 744} on the same tree.
evidence: checks[2] (unit-tests, exit 0, 744/744) vs test_inventory entries 'unittest.loader._FailedTest.tests.sofa.test_promote' and 'unittest.loader._FailedTest.tests.sofa.test_process_check_commands_guard'; the c3 guard evidence itself carries the caveat that the module 'is listed as unittest.loader._FailedTest in the inventory snapshot'.
suggested fix: Collect the test inventory in the same environment as the executed suite (same interpreter, PYTHONPATH=src) or record the inventory command beside the suite command; re-snapshot and confirm the ~50 flagged modules collect. Check to record: run the inventory collection in the suite environment and diff the collected names against the suite's 744. Until then guards must keep carrying the loader-failure caveat.
