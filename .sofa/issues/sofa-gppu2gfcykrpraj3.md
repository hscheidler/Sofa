---
schema: 1
id: sofa-gppu2gfcykrpraj3
title: 'Own work item, never part of this pull request: collect the inventory with
  the…'
type: chore
created: '2026-12-12T21:20:04Z'
author: sofa
source: null
external_ref: sofa:review-finding:02b562f68af7663f3c7ad1c2660aea53b83c20b7acdff6d6c7477e13b26b391d
links:
- type: discovered-from
  target: sofa-aaf09c53d27843ccbbe9c016f920d6c3
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
attachments: []
---

Independently found by the review of sofa-aaf09c53d27843ccbbe9c016f920d6c3 (pull request #66) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: process runner test-inventory collection (env lacking the suite's PYTHONPATH=src); symptom in supplied test_inventory: unittest.loader._FailedTest.tests.sofa.test_gateway_context and ~34 sibling entries
scenario: Any inventory collection runs unittest discovery without the import path the unit-suite command uses, so every module whose imports need src (sofa, diwan, ottoman) collects as a loader-failure placeholder instead of its cases.
expected: Inventory lists the real case ids for every module the suite collects under PYTHONPATH=src, with zero unittest.loader._FailedTest entries.
observed: ~35 _FailedTest placeholders including tests.sofa.test_gateway_context; per-case inventory unusable for coverage scoring; this review scored criteria from the executed suite and mutation proofs instead.
evidence: Supplied test_inventory listing vs runner-executed unit check 'PYTHONPATH=src python -m unittest discover -s tests -t . -p test_*.py' counts 454/454 exit 0 — a load failure in that run would appear as failures, so the listing's failures are collector-environment artifacts, not broken modules.
suggested fix: Own work item, never part of this pull request: collect the inventory with the suite's env (PYTHONPATH=src) and add a sensor asserting zero unittest.loader._FailedTest entries and that collected case ids match suite discovery; verification check: re-collect inventory at head 14751223 and diff case ids against unittest discovery under PYTHONPATH=src.
