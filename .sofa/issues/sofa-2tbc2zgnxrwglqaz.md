---
schema: 1
id: sofa-2tbc2zgnxrwglqaz
title: 'check: collect the inventory with the same environment as the unit-test check…'
type: chore
created: '2026-12-14T09:47:19Z'
author: sofa
source: null
external_ref: sofa:review-finding:0493ae4d48bbcb46bb1f3b24c5a2272dadbd10a38e4005c8e6e7664d61c1985d
links:
- type: discovered-from
  target: sofa-876882f29bee5d112c0b57ccdcece77e
- type: blocks
  target: sofa-3q35iumvozki4tcx
- type: duplicates
  target: sofa-5r2ergzivpubhjc6
attachments: []
---

Independently found by the review of sofa-876882f29bee5d112c0b57ccdcece77e (pull request #138) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: runner test inventory collection environment: tests.sofa.test_profile and ~40 other sofa modules listed as unittest.loader._FailedTest (e.g. tests.sofa.test_planner, tests.sofa.test_implement)
scenario: any step that checks a criterion's case id against the test inventory while the executed suite collects the same module fine under PYTHONPATH=src
expected: the inventory lists case ids for every module the suite collects, so 'case in inventory' checks pass without reconciliation
observed: the inventory environment cannot import many sofa modules (implementer suspects missing pyyaml or missing PYTHONPATH), so case ids surface as _FailedTest; this round verify-done had to score C1 from the executed suite plus guard proof instead of an inventory hit
evidence: supplied inventory shows unittest.loader._FailedTest for tests.sofa.test_profile and dozens of modules; executed suite at head collected and passed 677/677 with PYTHONPATH=src; verify handover and retrospective document the same gap
suggested fix: check: collect the inventory with the same environment as the unit-test check (PYTHONPATH=src, pyyaml importable) and confirm the modules import and their case ids appear; then remove the environment delta
