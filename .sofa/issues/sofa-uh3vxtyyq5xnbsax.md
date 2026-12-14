---
schema: 1
id: sofa-uh3vxtyyq5xnbsax
title: 'Add two Delivery.correct cases: a stub raising CorrectionLimit asserts park…'
type: chore
created: '2026-12-13T10:18:13Z'
author: sofa
source: null
external_ref: sofa:review-finding:027faebbfde98672f0d18410cf38f2099ee3c28db09a535f652820f73b3e4b7a
links:
- type: discovered-from
  target: sofa-193cbe48382f64d86911f0d8830ddf6a
attachments: []
---

Independently found by the review of sofa-193cbe48382f64d86911f0d8830ddf6a (pull request #86) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/delivery.py:353-367; tests/sofa/test_delivery.py:92-124
scenario: Ledger raises CorrectionLimit at the cap (the contract's primary failure signal), or returns normally on an accepted correction.
expected: CorrectionLimit parks with park_reason naming the cap and the round unchanged; a successful ledger call continues with the round incremented. Both branches pinned by tests.
observed: No supplied test executes either branch: the only Delivery.correct case (the new guard) drives a stub that TypeErrors on every call, so all corrections run the TypeError fallback. The CorrectionLimit→park path was already untested before this change — tests/sofa/test_delivery.py:1-63 covered check_verification, review_result, checks_pass only — so the change adds coverage without removing any.
evidence: CountingLedger.correction compares str round_ > int cap (tests/sofa/test_delivery.py:79-85), which raises TypeError unconditionally; no runnable test name in the executed inventory touches Delivery.correct (test_controller_* appear only as loader-failure entries).
suggested fix: Add two Delivery.correct cases: a stub raising CorrectionLimit asserts park (next_step parked, round unchanged, q-failed-work added) and a stub returning normally asserts continue with the round incremented — covering except CorrectionLimit and the else branch.
