---
schema: 1
id: sofa-atjhpydi72w6usqb
title: accept-receipt guards are documented as behavioural pins but only assert source
  text
type: chore
created: '2026-12-21T06:47:14Z'
author: sofa
source: null
external_ref: sofa:quality-review:400f0ba7240416bf18c2336efed16b7a
links:
- type: duplicates
  target: sofa-rpkrv3gczixvi4h7
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component delivery · component level
Location: tests/sofa/test_delivery_accept_receipts.py:1 module docstring, CandidateNeedBinding, ReceiptEqualityWidth
Observed: The stated guarantee (refusal of stale evidence and width of the receipt equality) is not verified; only the current source formatting is, and a harmless rename or reformat of accept turns both cases red without a behaviour change.
Expected: The docstring states the actual observation (source-text presence at this revision), or the tests exercise Delivery.accept with a stale head and with widened receipt state and assert the refusal message, matching the sibling accept/records suites.
Evidence: Docstring: "these guards pin the two promises that already hold at this revision and must survive it" and "Each needle is a promised fact of the change, not a snapshot of current output". Implementation: def accept_text(): return re.sub(r"\s+", " ", inspect.getsource(Delivery.accept)); CandidateNeedBinding asserts 'd["verification"]["head"] == head' and 'check_verification(d["verification"], criteria(m["done_criteria"])' in that text; ReceiptEqualityWidth asserts the normalised 'all(output.get(k) == v for k, v in json.loads(r["output"]).items()), "unbound verification receipt")' occurs exactly once. No Delivery is constructed and accept is never invoked in the file.
Suggested change: Add executed cases that build a Delivery and assert the stale-head refusal and receipt equality; keep source needles (if any) documented as compile-time reminders with the docstring saying so.
Impact: medium · Effort: m · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_delivery_accept_receipts -v; then rename a local in Delivery.accept without changing behaviour and observe both cases fail; conversely delete the head-equality clause and observe the case only fails at the string level.
Affected paths: tests/sofa/test_delivery_accept_receipts.py, src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The test module docstring tells maintainers these guards pin two consumer-visible promises of Delivery.accept (stale stored verification still refused; receipt equality stays model-field-only) and must survive the change, and it explicitly says each needle "is a promised fact of the change, not a snapshot of current output". The cases, however, only run inspect.getsource(Delivery.accept) and match literal, whitespace-normalised source needles; Delivery.accept is never called, so neither the stale-head refusal nor the receipt comparison is observed. Either execute the behaviour (as the sibling records suites do) or narrow the docstring to what is actually verified, so the documentation does not overstate the guard.
Finding key: accept-receipt-doc-vs-source-guard
