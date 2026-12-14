---
schema: 1
id: sofa-zgc4tvzorx2lp5sc
title: 'File as its own work item, never part of this pull request: re-collect the…'
type: chore
created: '2026-12-14T01:14:06Z'
author: sofa
source: null
external_ref: sofa:review-finding:aee7faa55a79c6ce22914b2dca0570a8d63e8d9d152c761f430af904ef3470c8
links:
- type: discovered-from
  target: sofa-9b3a28c821dafdbade2c4e1dcb58662d
- type: blocks
  target: sofa-ees7fhjkxc2f7hms
- type: duplicates
  target: sofa-uv3jszbbnzwnccie
attachments: []
---

Independently found by the review of sofa-9b3a28c821dafdbade2c4e1dcb58662d (pull request #117) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: runner-collected test inventory (input test_inventory), e.g. unittest.loader._FailedTest rows for tests.sofa.test_dashboard, tests.sofa.test_project_optional_arg and roughly forty other modules
scenario: Reviewers and guard accounting consume the runner's test inventory to reason about coverage, case membership and weakening.
expected: The inventory lists the modules and cases that actually collect in the check environment.
observed: Dozens of _FailedTest loader rows, including modules proven to execute this round: tests.sofa.test_dashboard (its CLI case ran under the executed C4 mutation proof) and tests.sofa.test_project_optional_arg (its five cases are the 641 to 646 delta with failures empty). The inventory is stale for the environment the suite ran in.
evidence: Executed unit suite 646/646 (baseline 641/641, failures empty); executed guard_proofs ran cases from both named modules; count arithmetic 641+5=646 contradicts the loader-failure rows.
suggested fix: File as its own work item, never part of this pull request: re-collect the inventory with the same interpreter and PYTHONPATH as the executed 646/646 run, reconcile every _FailedTest row against actually executed modules, and record which collection step produced the stale set.
