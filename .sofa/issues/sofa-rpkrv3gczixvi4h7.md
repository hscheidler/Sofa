---
schema: 1
id: sofa-rpkrv3gczixvi4h7
title: Assert delivery behaviour instead of matching production source text in tests
type: chore
created: '2026-12-21T06:52:54Z'
author: sofa
source: null
external_ref: sofa:quality-review:83c7d05c7afd5d7aa7f5a582f793cfe0
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: tests/sofa/test_delivery_accept_receipts.py:CandidateNeedBinding / ReceiptEqualityWidth; tests/sofa/test_delivery_records_guards.py:_branch; tests/sofa/test_delivery_sources.py:DeliverySourceGuard.test_packet_asks_the_base_revision_for_diff_touched_bodies
Observed: Tests pin implementation text rather than observable behaviour, so they document the current code shape and break on refactors that keep the contract.
Expected: Tests that call the function under test with a stale head, a contradicting record or a two-commit repository and assert the refusal/packet contents, so the contract is stated in behaviour.
Evidence: `accept_text()` returns `re.sub(r"\s+", " ", inspect.getsource(Delivery.accept))` and the tests assert needles such as `'d["verification"]["head"] == head'`; `_branch(marker, end_marker)` slices `inspect.getsource(Delivery._advance)` between `step == "check-build"` and `step == "verify-done"`; the sources guard's whole case is `self.assertIn('context["base_sources"] = source_bodies(tree, d["base"], touched_src)', inspect.getsource(Delivery._advance))`.
Suggested change: Convert the source-needle cases into executable cases: build a Delivery with a stored verification bound to another head and assert the refusal; drive verify-done with a nonzero-exit record and assert the correct/park route; assert the assembled packet's base_sources contents rather than the assignment line.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Mutation check: rename a local inside Delivery.accept or reorder the check-build branch and confirm the behaviour tests still pass while the intended regression still fails
Affected paths: tests/sofa/test_delivery_accept_receipts.py, tests/sofa/test_delivery_records_guards.py, tests/sofa/test_delivery_sources.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Several delivery tests verify promises by whitespace-normalising `inspect.getsource(...)` and asserting on substrings or on source slices between markers. A reader of such a test learns what the source currently looks like, not what the behaviour is, and any harmless rename or reordering turns the guard red while a behaviour regression that preserves the needle stays green. Driving the real function (a stale-head accept, a verify-done reply contradicted by a stored record) would express the same contract and stay readable.
Finding key: delivery-source-text-tests
