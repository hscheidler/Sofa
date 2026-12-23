---
schema: 1
id: sofa-j3n3kiqv6ji7kcwx
title: delivery_key replay identity is an unversioned digest of a mutable pin
type: chore
created: '2026-12-21T06:40:33Z'
author: sofa
source: null
external_ref: sofa:quality-review:8ef9bd918d452088318c60de6057794e
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component delivery · class level
Location: src/sofa/delivery.py:Delivery.model
Observed: A stored run's replay identity is the raw digest of an evolving pin mapping, with no schema/version field and no migration path for existing rows.
Expected: The replay key includes a stable format version and a canonicalized field set, or the stored run records the pin schema version so recovery can explicitly adopt, migrate or refuse old identities instead of silently missing them.
Evidence: tests/sofa/test_delivery_pin_actor.py asserts candidate["delivery_key"] == digest(key_input) where key_input is built by filtering out delivery_key, recovery_event, claim_actor; the comment says delivery_key remains byte-identical for every already-stored publishing/done run. The documented lookup in Delivery.model queries runs by json_extract(pin,'$.delivery_key').
Suggested change: Define a versioned canonical pin projection for delivery_key, store that version with the run, and add a recovery test covering an existing ledger row created with the previous projection.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add a test that inserts a run with a legacy delivery_key shape, changes the pin mapping (add one harmless field), and asserts recovery either finds the prior run through a versioned key or refuses with a named incompatible-key message; run python -m unittest tests.sofa.test_delivery_pin_actor.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_pin_actor.py, src/diwan/__init__.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery.model admits a run with delivery_key = digest(pin) and the replay lookup matches stored publishing/done runs by json_extract(pin,'$.delivery_key'). tests/sofa/test_delivery_pin_actor.py reconstructs the key input by excluding delivery_key, recovery_event and claim_actor, proving the digest recipe is an implicit persisted format. There is no version marker in the key or stored run, so adding, removing or reordering pin fields silently changes replay identity and can orphan reserved/publishing rows or collide with unrelated ones.
Finding key: delivery-key-unversioned
