---
schema: 1
id: sofa-qp6aiqzlujhkzgwd
title: 'File as its own work item (never part of this PR): collect the inventory with…'
type: chore
created: '2026-12-14T09:14:44Z'
author: sofa
source: null
external_ref: sofa:review-finding:a784496de99fb9b7e1b2ec7fc094a8cf5507014855d5f06303751b57fa101c07
links:
- type: discovered-from
  target: sofa-7e160c0f4121ad2eb3b1d7549c3c75f7
- type: duplicates
  target: sofa-uv3jszbbnzwnccie
attachments: []
---

Independently found by the review of sofa-7e160c0f4121ad2eb3b1d7549c3c75f7 (pull request #134) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: test inventory snapshot (~50 modules listed as unittest.loader._FailedTest, incl. tests.sofa.test_promote and tests/sofa/test_process_check_commands_guard.py)
scenario: Review or guard tooling tries to confirm a case-level pin from the inventory and cannot, because the snapshot lists the module as a collection failure while the executed suite collects and passes it (744/744).
expected: The inventory lists the same collected case names the executed suite runs.
observed: Snapshot entries appear as unittest.loader._FailedTest; per-case identity for tests.sofa.test_promote and the c8 guard module cannot be confirmed from the inventory this round.
evidence: Supplied test_inventory listing; guard evidence 'case already exists at head 7c135c2 and is green on the 744/744 baseline'; runner check counts 744/744 with the unfiltered pattern. Root cause (collection env/command of the snapshot) not verified.
suggested fix: File as its own work item (never part of this PR): collect the inventory with the same command/env as the pinned unit check (PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'), re-emit the snapshot, and verify tests.sofa.test_promote and the c8 guard module list real case names.
