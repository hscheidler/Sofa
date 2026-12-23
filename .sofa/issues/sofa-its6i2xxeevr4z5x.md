---
schema: 1
id: sofa-its6i2xxeevr4z5x
title: accept receipt guard raises base Exception and discriminates only by message
  text
type: chore
created: '2026-12-21T06:54:39Z'
author: sofa
source: null
external_ref: sofa:quality-review:c96ab513a794fc34e9e379b00f3dd5e8
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component delivery · function level
Location: tests/sofa/test_delivery_records.py:AcceptBehaviour.test_contradicted_pass_is_refused_at_accept
Observed: Accept's refusal is only pinned by (a) source-text needles in test_delivery_accept_receipts.py and (b) a base-Exception assertion here; no case executes accept and observes the refusal type and cause.
Expected: The case asserts the specific refusal contract (`Refused`) and, ideally, executes accept on a fixture that cannot mask fixture errors (a real Delivery or a builder that raises only the expected refusal).
Evidence: Recorded observation: "`with self.assertRaises(Exception) as caught:` catches the base Exception rather than a specific refusal type; the case passes for any exception whose text contains \"missing independent verification\", so an AttributeError/TypeError arising from the hand-built fixture (object.__new__(Delivery), stubbed ledger/Db/Tx) is indistinguishable from the intended refusal unless the message happens to differ." The refusal line in Delivery.accept is the same `need(..., "missing independent verification, protected sensor or LGTM on this candidate")` pinned by tests/sofa/test_delivery_accept_receipts.py.
Suggested change: Replace `assertRaises(Exception)` with `assertRaises(Refused)` and assert the refusal text; add one executed accept case with a contradicted criterion record so the behaviour, not the string, is observed.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Mutate the accept refusal to `raise KeyError(...)` or to a bare `return False` and run `python -m unittest tests.sofa.test_delivery_records -v`; the current assertion must be shown to stay green before the fix and red after.
Affected paths: tests/sofa/test_delivery_records.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The contradicted-pass guard at accept builds a Delivery with `object.__new__` and stubbed ledger/Db/Tx, then asserts with `assertRaises(Exception)` and a substring of the refusal message. Any exception type whose text contains the needle passes, and the message is the only discriminator, so an AttributeError/TypeError produced by the hand-built fixture is scored as the intended refusal and a change of refusal type (e.g. KeyError from an unguarded state read) is invisible.
Finding key: accept-contradicted-pass-exception-width
