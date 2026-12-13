---
schema: 1
id: sofa-nmy7jrgkh7lmu6kq
title: File as its own work item, not part of sofa-769a527f874aa17ed6ead0131357b120:…
type: chore
created: '2026-12-13T00:03:10Z'
author: sofa
source: null
external_ref: sofa:review-finding:51e4f46815d469fd82bd68f9ec69a5520cc99195070b12a47bc4b8673e76b390
links:
- type: discovered-from
  target: sofa-769a527f874aa17ed6ead0131357b120
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
attachments: []
---

Independently found by the review of sofa-769a527f874aa17ed6ead0131357b120 (pull request #71) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: runner test inventory (~30 unittest.loader._FailedTest entries, e.g. tests.ottoman.test_store, tests.sofa.test_implement, tests.sofa.test_runner) versus the executed unit-tests run (exit 0, 476/476)
scenario: An operator reads the collected test inventory to judge suite coverage and finds ~30 modules represented only by unittest.loader._FailedTest placeholders (import failure at collection time), while the executed discovery run is fully green.
expected: Inventory and executed run agree, or the discrepancy is explicitly explained (different collection environment/command, deliberate naming by the suite-integrity mechanism), so coverage-gap decisions are not made from a distorted inventory.
observed: Unreconciled: if the placeholders had run in the executed environment they would fail with nonzero exit, so the inventory was evidently collected in a different environment (e.g. without PYTHONPATH=src) — but no record states how or where. Verify itself records 'cannot reconcile _FailedTest inventory entries against 476/476 counts' as a could_not_reach item. Untouched by this diff.
evidence: Runner test inventory _FailedTest entries; unit-tests check exit 0 with counts 476/476; verification.coverage.could_not_reach entry flagging the unreconciled counts as a pre-existing mechanism; tests.sofa.test_suite_integrity.DiscoveryGuardTests present and green.
suggested fix: File as its own work item, not part of sofa-769a527f874aa17ed6ead0131357b120: document how the test inventory is collected (environment and command) and reconcile the _FailedTest entries with the executed discovery run, or have the inventory label collection failures explicitly.
