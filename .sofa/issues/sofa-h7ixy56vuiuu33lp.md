---
schema: 1
id: sofa-h7ixy56vuiuu33lp
title: Unify two public names for the same unsettled-reservation query
type: chore
created: '2026-12-24T06:17:12Z'
author: sofa
source: null
external_ref: sofa:quality-review:9def05b2eab9dfa71698d7ff8de2bcdf
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component ledger · component level
Location: src/diwan/__init__.py:Ledger.unsettled_reservations
Observed: Two public methods with identical behavior and identical undocumented selection rule.
Expected: One canonical read method for 'reserved run with a pending request'; any legacy alias explicitly marked deprecated and delegating.
Evidence: Observed: `def unsettled_reservations(self): return self.reserved_with_pending()`; docstring states 'One reader under the older name: ``reserved_with_pending`` is the same read-only query'. Both names are public on the only class in the module.
Suggested change: Delete `unsettled_reservations` (or convert it to a one-line deprecated alias with a docstring saying which name is canonical), and update the remaining callers to `reserved_with_pending`.
Impact: medium · Effort: s · Confidence: high
Check/sensor: grep -n 'def unsettled_reservations\|def reserved_with_pending' src/diwan/__init__.py plus tests/sofa/test_reserved_with_pending_reader.py
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`Ledger.unsettled_reservations` is a pure pass-through to `Ledger.reserved_with_pending`, and the docstring documents them as the same read-only query. Two public names for one concept force every caller to pick one and forbid changing either without mirroring; the extra name is pure contract surface. Keep one method, and if the older name must survive, make it a thin deprecated alias documented as such (or delete it once callers are enumerated) rather than a peer of equal standing.
Finding key: ledger-duplicate-reservation-reader
