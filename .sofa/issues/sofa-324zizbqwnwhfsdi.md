---
schema: 1
id: sofa-324zizbqwnwhfsdi
title: Refuse missing done_criteria instead of defaulting to empty
type: chore
created: '2026-12-25T06:56:32Z'
author: sofa
source: null
external_ref: sofa:quality-review:b428b362939bc587decbe148935e4fd9
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component delivery · component level
Location: src/sofa/delivery.py:Delivery.accept
Observed: A missing `done_criteria` field is changed to an empty list during the acceptance authorization path instead of producing a controlled refusal. The acceptance gate then evaluates a weaker criteria set.
Expected: Missing or invalid `done_criteria` is refused with a controlled error; acceptance does not mutate the durable authorization input to make it pass.
Evidence: Observation records `accept` reading raw `task['metadata']['sofa']['delivery']` sub-dicts and rewriting a missing key via `m.setdefault("done_criteria", [])`; the guard comment admits a durable record 'lost its done criteria' and that a bare KeyError must not escape.
Suggested change: In `Delivery.accept`, validate `done_criteria` before use and raise `Refused` when it is absent or not a non-empty list of valid criteria. Remove the `setdefault` repair; if state corruption is possible, report a distinct corruption refusal.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Add an acceptance test with task metadata missing `done_criteria` and assert `Refused` is raised without persisting a repaired empty list. Run `python -m unittest tests.sofa.test_delivery_accept_receipts`.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_accept_receipts.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

`Delivery.accept` mutates task metadata with `m.setdefault("done_criteria", [])` when the durable record lacks done criteria. Missing authorization data is silently converted to an empty criteria set rather than refusing. A corrupted or forged durable record can therefore weaken the merge gate by removing the listener criteria that verification is supposed to bind to. Treat missing or malformed `done_criteria` as a refusal and do not repair authorization state during acceptance.
Finding key: delivery-accept-empty-done-criteria
