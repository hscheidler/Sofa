---
schema: 1
id: sofa-vrbcms2qsmy5csdr
title: Ledger fetches pins as raw JSON and re-parses them in ~7 places with no typed
  accessor
type: chore
created: '2026-12-24T06:32:36Z'
author: sofa
source: null
external_ref: sofa:quality-review:90de954a742eb78591bf58a72687b022
links:
- type: duplicates
  target: sofa-2ht2c5dnx4uukbde
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component ledger · file level
Location: src/diwan/__init__.py:Ledger.settle
Observed: Pin decoding and key access are open-coded at ~7 sites; field names like 'routes', 'classifier_slot', 'claim_actor' are string literals scattered across methods.
Expected: A single pin accessor/object owns decoding and field access, so a column or key rename touches one place.
Evidence: `json.loads(db.execute("SELECT pin FROM runs WHERE id=?", (q["run"],)).fetchone()[0])` walks Ledger -> transaction connection -> cursor -> row -> JSON text -> dict in one expression. The same multi-step navigation to a pin recurs in Ledger.begin_request (`json.loads(r["pin"])["routes"]`, `json.loads(r["pin"]).get("allowance", 0)`), Ledger.admit, Ledger.defer_local_attempt, Ledger.retire_local_attempt (two sites) and Ledger.reserved_with_pending consumers; ~7 sites, no typed pin accessor.
Suggested change: Add a `_pin(db, run_id)` helper plus a small Pin class/wrapper exposing routes, classifier_slot, claim_actor, allowance, and use it in settle/begin_request/admit/defer/retire.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: grep -n "json.loads.*pin\|pin\[" src/diwan/__init__.py and the diwan/ledger tests
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Multiple methods reach through the transaction connection and cursor into the `pin` JSON column and decode it inline (`json.loads(db.execute("SELECT pin FROM runs WHERE id=?"...)...)`, `json.loads(r["pin"])["routes"]`, `pin.get(...)` key probing). The dict's key set and invariants live nowhere, unknown keys silently default, and any storage change leaks to every call site. Introduce a small pin accessor/type owning the field set and decode it once.
Finding key: ledger-pin-json-raw
