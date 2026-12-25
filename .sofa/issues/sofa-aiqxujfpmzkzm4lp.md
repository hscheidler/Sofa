---
schema: 1
id: sofa-aiqxujfpmzkzm4lp
title: Replace record_observation capability probing with an explicit storage adapter
type: chore
created: '2026-12-25T06:21:47Z'
author: sofa
source: null
external_ref: sofa:quality-review:6ad6ee39ea68b12affd36315fcb65fe8
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component delivery · class level
Location: src/sofa/promote.py:Promoter.record_observation
Observed: Storage destination and durability semantics are selected by duck-typing at call time, and a missing capability silently degrades instead of reporting an incompatible store.
Expected: The store exposes a declared observation-writing protocol or adapter chosen at construction; production stores that lack the required capability fail fast, while test-only legacy behavior is confined to an explicit test adapter.
Evidence: The method switches among the Ottoman memory API and file_note by hasattr(self.store, 'memory_put') and hasattr(self.store, 'memory_keys'); the comment says lightweight test doubles without the memory API keep the legacy follow-up filing path.
Suggested change: Define an explicit observation-store interface or adapter factory, inject the selected implementation, and remove runtime hasattr-based fallback from record_observation.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Add a unit test with a store that implements memory_put but not memory_keys; assert a configuration/protocol error and that file_note is not called. Run the relevant promote/delivery test module after wiring the adapter.
Affected paths: src/sofa/promote.py, tests/sofa/test_delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Promoter.record_observation chooses its persistence path with hasattr checks for memory_put and memory_keys and falls back to file_note when either is missing. A partially configured or version-skewed store therefore silently writes observations through a different, legacy path instead of failing, so the same operation may persist to different stores depending on which methods happen to exist.
Finding key: record-observation-duck-storage
