---
schema: 1
id: sofa-25efs7pmius4lh55
title: Bound and standardize the JSON pin contract into a typed value
type: chore
created: '2026-12-24T06:11:52Z'
author: sofa
source: null
external_ref: sofa:quality-review:c42f0b0ec3cd134eb85355a3e78df9f6
links:
- type: duplicates
  target: sofa-5jqxs2otg4qy5j5b
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component ledger · component level
Location: src/diwan/__init__.py:classifier_pin / project_flat_rate_pin / Ledger.begin_request / Ledger.settle / report
Observed: Pin shape is a primitive dict with no owner, so unknown or missing keys silently take defaults and decoding logic is duplicated.
Expected: One typed/validated representation of a pin owns its field set, decoding and invariants, and all ledger methods consume it.
Evidence: Sites use `pin.get("routes", [])`, `pin.get("classifier_slot")`, `pin.get("claim_actor")`, `pin.get("process")`, `pin.get("step")`, `pin["reserve_usd"]`, `pin[k] for k in ("tokens","iterations")`, `pin.get("allowance", 0)`, `stored.get("step_log")`, and SQL `json_extract(pin,'$.classifier_slot')`; settle decodes a pin with `json.loads(db.execute("SELECT pin FROM runs WHERE id=?", ...).fetchone()[0])`.
Suggested change: Add a pin dataclass or dict-wrapper with decode/validate helpers and replace direct pin indexing, json.loads and json_extract based validation with calls to it.
Impact: medium · Effort: l · Confidence: medium
Check/sensor: New unit tests for the pin accessor covering missing, malformed and valid pin objects, plus a source check that json.loads of run pins occurs only in the accessor.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The pin is a bare dict whose keys are revalidated ad hoc across classifier_pin, project_flat_rate_pin, admit, begin_request, defer_local_attempt, retire_local_attempt and report. Misspelled keys silently default and the decode chain (`json.loads(db.execute(...).fetchone()[0])`) recurs in many methods. Introduce a small Pin type or accessor module with validated fields and decoding, and use it at every site.
Finding key: ledger-pin-primitive
