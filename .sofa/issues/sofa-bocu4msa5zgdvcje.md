---
schema: 1
id: sofa-bocu4msa5zgdvcje
title: File a work item to regenerate or repair test-inventory collection so it…
type: chore
created: '2026-12-15T15:39:03Z'
author: sofa
source: null
external_ref: sofa:review-finding:55db87dab6ad479d8f2046b64847426ff81590d7637ec5e0209f5b65688dcc73
links:
- type: discovered-from
  target: sofa-1111d7a78f5017f1b6d178efb6854a8f
- type: duplicates
  target: sofa-f5vxia6iizzuggg2
attachments: []
---

Independently found by the review of sofa-1111d7a78f5017f1b6d178efb6854a8f (pull request #232) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: runner test-inventory collection for task sofa-1111d7a78f5017f1b6d178efb6854a8f (supplied metadata artifact, not repository code; no repo file touched by this diff)
scenario: A reviewer or verifier consumes the supplied test inventory as the inventory of record for what the suite collects at a revision, alongside the executed check results.
expected: Inventory entries name modules and cases that import and collect in the same environment in which the suite is executed, so inventory and executed counts agree.
observed: The inventory lists unittest.loader._FailedTest placeholders for ~40 modules, including tests.sofa.test_decisions — the very module this task modifies — while the executed unfiltered suite at head 5a73bbb reports 1003/1003 passed, exit 0. A _FailedTest placeholder errors when run and no errors were recorded, and the guard proof shows the named new case in that module executed and failed under mutation, so the inventory was collected in a different or broken context; the root cause is not determinable from the supplied artifacts (collection context not inspectable).
evidence: test_inventory entries 'unittest.loader._FailedTest.tests.sofa.test_decisions' and ~39 sibling placeholders vs checks[name=unit-tests] exit 0, counts {passed:1003,total:1003} at head (1001/1001 at base); guard_proofs entry for tests.sofa.test_decisions.ManualGateTests.test_decide_accepts_an_identical_replay_and_stays_unchanged with proof 'pass' (case failed under the src/sofa/decisions.py:95-97 mutation, passes pristine).
suggested fix: File a work item to regenerate or repair test-inventory collection so it reflects the environment in which the suite executes: rerun discovery with the same command and environment as the executed suite (PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py') and diff against the stored inventory; if the _FailedTest placeholders persist, inspect the discovery/collection code (tests.sofa.test_suite_integrity.DiscoveryGuardTests already pins discovery shape). This item never blocks this pull request: the executed suite and mutation proof carry the evidence of record for C1.
