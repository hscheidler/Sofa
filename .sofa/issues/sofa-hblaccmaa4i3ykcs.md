---
schema: 1
id: sofa-hblaccmaa4i3ykcs
title: Refuse corrupt candidate state instead of mutating done_criteria during accept
type: chore
created: '2026-12-25T06:15:19Z'
author: sofa
source: null
external_ref: sofa:quality-review:2ad429bdff0a12e180214529c47798cf
links:
- type: duplicates
  target: sofa-zhl7ltxinp2m2kov
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component delivery · component level
Location: src/sofa/delivery.py:Delivery.accept
Observed: Acceptance mutates a durable candidate while reading it and handles only one missing field specially; different corrupt records produce either silent empty criteria or an unclassified KeyError.
Expected: Acceptance is read-only until its final commit, validates all required candidate fields through one schema/validator, and refuses missing or malformed fields with a clear Refused error without changing the task.
Evidence: Recorded observation: accept indexes d['review'], d['verification'], d['protected'], d['baseline'], and d['criterion_records'] directly, and rewrites a missing key with m.setdefault('done_criteria', []); the guard comment says a durable record 'lost its done criteria' and a bare KeyError must not escape.
Suggested change: Extract a candidate-state validator that checks required delivery fields and returns a typed or explicitly refused result. Remove setdefault from accept; if legacy repair is needed, implement it as a dedicated migration that persists atomically before acceptance.
Impact: high · Effort: m · Confidence: medium
Check/sensor: python -m unittest tests.sofa.test_delivery_accept_replay tests.sofa.test_delivery_accept_receipts; add a case with done_criteria removed that asserts Refused and asserts the task metadata is unchanged.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_accept_replay.py, tests/sofa/test_delivery_accept_receipts.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Delivery.accept reads deep fields from the durable delivery record and silently repairs one missing invariant by assigning m['done_criteria'] = [] via setdefault. A candidate that lost its done criteria can therefore be processed as having zero criteria, while other missing fields still raise bare KeyError. Acceptance should validate the candidate state up front and refuse corrupt or old-shaped records explicitly; any migration should be a separate, explicit state transition.
Finding key: delivery-accept-mutates-missing-criteria
