---
schema: 1
id: sofa-ij5g7jdsgd2uxajb
title: Re-collect the test inventory at the candidate revision and record its…
type: chore
created: '2026-12-14T02:41:14Z'
author: sofa
source: null
external_ref: sofa:review-finding:6c97aabd08f6930607ebf0f74beb1db08a2eef755969dae809b3b182cd57a74f
links:
- type: discovered-from
  target: sofa-9b3a28c821dafdbade2c4e1dcb58662d
- type: duplicates
  target: sofa-uv3jszbbnzwnccie
attachments: []
---

Independently found by the review of sofa-9b3a28c821dafdbade2c4e1dcb58662d (pull request #117) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: test_inventory supplied to review (unittest.loader._FailedTest rows for tests.sofa.test_dashboard, tests.sofa.test_project_optional_arg, tests.sofa.test_project_file_title and ~30 other modules)
scenario: The runner or a later verification consumer reads the collected inventory and concludes that the modules carrying this change's error-path guards (and many suite modules) fail to load, discounting or duplicating the green evidence.
expected: The collected inventory lists exactly the modules the executed discovery run collects at the revision under review, with provenance recorded.
observed: The inventory carries loader-failure rows while the executed candidate run is 651/651 exit 0 - loader failures would have failed the run - so the rows are stale, exactly as verify-done already recorded in verification.not_verified and handover.remains ('file inventory-staleness item for the runner'); this is a restatement of a problem the previous round already reported in verify output, not a genuinely new finding, so it is not divergence.
evidence: Supplied test_inventory rows read; executed runner checks in verification.coverage (651/651 candidate, 641/641 baseline, both exit 0) directly contradict the rows; the contradiction is arithmetic and recorded by the runner itself.
suggested fix: Re-collect the test inventory at the candidate revision and record its provenance; until then treat executed check results, not inventory rows, as decisive for module collection.
