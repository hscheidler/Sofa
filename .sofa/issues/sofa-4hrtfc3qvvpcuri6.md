---
schema: 1
id: sofa-4hrtfc3qvvpcuri6
title: The delivery run-pin key is not exposed, so consumers re-derive delivery_key
  by subtracting fields from the admitted dict
type: chore
created: '2026-12-21T06:45:27Z'
author: sofa
source: null
external_ref: sofa:quality-review:862320d222e9c411d34c1987a7d0b2ce
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component delivery · component level
Location: src/sofa/delivery.py:Delivery.model (pin digest / delivery_key)
Observed: The only way for a consumer to check the key contract is to intercept the ledger admission and subtract field names by hand; nothing declares which fields feed the key.
Expected: A named function produces the pin and its delivery_key from the task and route inputs, Delivery.model calls it, and a consumer/test calls the same function instead of guessing the excluded fields.
Evidence: tests/sofa/test_delivery_pin_actor.py: key_input = {k: v for k, v in candidate.items() if k not in ("delivery_key", "recovery_event", "claim_actor")}; self.assertEqual(candidate["delivery_key"], digest(key_input)), with the comment 'claim_actor is added to the admitted dict after digest(pin), so it must stay out of the digest input'. The test reaches this via Delivery.__new__ and a _RefusingGateway that raises _Stopped from health(), i.e. it drives model() to the point of admission only to capture the admitted dict.
Suggested change: Extract the pin construction and digest into a module-level function (e.g. pin(task, bundle, route, version) -> (pin, delivery_key)) in delivery.py or the ledger-facing module, have Delivery.model call it, and rewrite the pin-actor test to call that function directly.
Impact: medium · Effort: s · Confidence: high
Check/sensor: New test: build the pin inputs for a task, call the exposed key function, assert it equals the delivery_key on the dict Delivery.model admits; mutation adding a new task field to the digest changes the key and fails. Grep for the subtraction idiom: grep -rn 'claim_actor")\|recovery_event"' tests/sofa.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_pin_actor.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery.model builds a pin, digests it into delivery_key and admits it through the ledger. Consumers that need to reason about replay/idempotency (the pin-actor sensor is the only visible one) cannot call anything that produces the key: they reconstruct the digest input by dropping the keys that are added after hashing (delivery_key, recovery_event, claim_actor) and compare digests. That is an undocumented assumption about ordering inside a method, and it silently breaks the moment another key is added before or after the digest.
Finding key: delivery-pin-key-contract
