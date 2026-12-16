---
schema: 1
id: sofa-2jtujbqrtjtnu7xy
title: Re-collect the inventory in the check environment at the audited revision and…
type: chore
created: '2026-12-14T02:41:10Z'
author: sofa
source: null
external_ref: sofa:review-finding:1a23e6e6087ad70b939d3723a47401649cf7fce0c8221cddf8e8b5862e3eb7ce
links:
- type: discovered-from
  target: sofa-9b3a28c821dafdbade2c4e1dcb58662d
- type: duplicates
  target: sofa-5r2ergzivpubhjc6
attachments: []
---

Independently found by the review of sofa-9b3a28c821dafdbade2c4e1dcb58662d (pull request #117) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: process runner test-inventory snapshot supplied with this task (rows such as unittest.loader._FailedTest.tests.sofa.test_dashboard, tests.sofa.test_project_optional_arg, tests.sofa.test_project_file_title)
scenario: A reviewer, verify step or protection audit consumes the supplied per-case inventory to judge module health or coverage on this or a future change.
expected: Inventory rows must match the check environment at the audited revision: a listed module either enumerates its cases or its loader failure is real there.
observed: Roughly thirty rows are loader failures while the executed run collects the same modules green: suite 651/651 exit 0, delta 641+10=651 accounts for all ten new cases, and the executed C4/C5 mutation proofs ran cases from test_dashboard and test_project_optional_arg. The contradiction is unexplained and has now appeared in two consecutive rounds; a genuinely failing-to-load module could hide among rows assumed stale.
evidence: Supplied test_inventory compared against checks[].counts (651/651 exit 0) and guard_proofs in this input; not caused by this diff — the collection step is unchanged by it.
suggested fix: Re-collect the inventory in the check environment at the audited revision and record provenance (command, revision, environment) with the snapshot; treat loader-failure rows as hard signals unless the snapshot's provenance explains them. Filed as its own item; must not hold this pull request.
