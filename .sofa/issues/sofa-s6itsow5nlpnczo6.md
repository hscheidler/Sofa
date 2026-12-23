---
schema: 1
id: sofa-s6itsow5nlpnczo6
title: Delivery.accept's contract is pinned only by inspect.getsource text needles,
  so it has no executable guarantee
type: chore
created: '2026-12-21T06:42:59Z'
author: sofa
source: null
external_ref: sofa:quality-review:22d4c8f04e403acc06d1f8dc6b92ad28
links:
- type: duplicates
  target: sofa-rpkrv3gczixvi4h7
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component delivery · component level
Location: src/sofa/delivery.py:Delivery.accept; tests/sofa/test_delivery_accept_receipts.py; tests/sofa/test_delivery_records.py:AcceptWiring
Observed: No test observes a mismatched records head being refused; the contract exists only as text that survives unless the exact statement is reformatted.
Expected: Behavioural contract tests that exercise accept with a records head differing from the acceptance head and with a widened receipt, asserting the refusal type and message, so both refactors and regressions are classified correctly.
Evidence: tests/sofa/test_delivery_accept_receipts.py: `accept_text()` is `re.sub(r"\s+ ", " ", inspect.getsource(Delivery.accept))` and the guards assert `self.assertIn('d["verification"]["head"] == head', text, ...)` and `assertEqual(accept_text().count(<needle>), 1, ...)`; test_delivery_records.py AcceptWiring asserts `self.assertIn('records.get("head") == head', text)`. The sibling AcceptBehaviour fixture (`object.__new__(Delivery)`, stubbed ledger/Db/Tx) always sets `criterion_records={"head": self.HEAD, ...}` and varies only the exit code, so the mismatched-head refusal is never executed.
Suggested change: Extract accept's candidate checks into a small pure function (e.g. candidate_refusal(d, task, head, records)) that can be called directly from tests, and assert its typed refusal for stale head, mismatched records head and widened receipt instead of reading acceptance source text.
Impact: medium · Effort: m · Confidence: high
Check/sensor: New test tests/sofa/test_delivery_records.py:AcceptBehaviour.test_mismatched_records_head_refuses using the existing stubbed fixture, asserting Refused (not a text needle); python -m unittest tests.sofa.test_delivery_records -v; the existing source-text cases can then be reduced.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_accept_receipts.py, tests/sofa/test_delivery_records.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The acceptance preconditions (stored verification bound to this head, records head equal to the accepted head, receipt equality over model fields only) are asserted as whitespace-normalised source text. A refactor breaks the guards without changing behaviour, and a behavioural regression inside the pinned text passes as long as the string survives. Expected: executed cases that call accept with a stale-head records map and a mismatched receipt and assert a typed refusal.
Finding key: accept-contract-only-source-needles
