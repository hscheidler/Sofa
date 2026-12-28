---
schema: 1
id: sofa-zhl7ltxinp2m2kov
title: Validate persisted delivery metadata instead of repairing corruption with setdefault
type: chore
created: '2026-12-25T06:18:25Z'
author: sofa
source: null
external_ref: sofa:quality-review:3cb946f27c85dd1944fc15fd5af7e65f
links:
- type: duplicates
  target: sofa-udvxilimcjtkyp6n
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component delivery · class level
Location: src/sofa/delivery.py:Delivery.accept
Observed: A missing durable field can be silently defaulted to an empty value or fail through an untyped nested lookup, so acceptance behavior depends on how the record was damaged or which schema produced it.
Expected: Persisted delivery records have an owned schema/version; malformed, truncated, or incompatible records produce one controlled refusal naming the missing/invalid field and are not modified in place.
Evidence: accept indexes raw nested fields such as d['review']['verdict'], d['verification']['head'], d['protocol'], d['baseline'] and d['criterion_records'], and rewrites a missing key via m.setdefault('done_criteria', []); the surrounding comment acknowledges a durable record can 'lose its done criteria' and that a bare KeyError must not escape.
Suggested change: Introduce a delivery-state codec/version field used by writers and readers. Validate all required nested keys before acceptance, remove the setdefault repair, and raise Refused on corruption or unsupported versions while leaving the source record untouched.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Add a Delivery.accept test with task metadata missing done_criteria and each required delivery head field; assert Refused with a field-specific message and unchanged metadata. Existing acceptance suites: python -m unittest tests.sofa.test_delivery_accept_receipts tests.sofa.test_delivery_accept_replay
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_accept_receipts.py, tests/sofa/test_delivery_accept_replay.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Delivery.accept reads the durable task['metadata']['sofa']['delivery'] structure by raw key and silently repairs a missing done_criteria field with setdefault('done_criteria', []). A truncated, partially written, or old-format delivery record is therefore converted into an apparently valid empty value instead of being refused, while other missing nested keys (review/verification/criterion_records heads) can still escape as KeyError or an opaque refusal. Define a single versioned decoder for persisted delivery state that validates required fields and refuses corrupt records without mutating them; migrations must be explicit and versioned.
Finding key: delivery-state-raw-setdefault
