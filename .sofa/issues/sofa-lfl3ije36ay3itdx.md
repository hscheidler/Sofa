---
schema: 1
id: sofa-lfl3ije36ay3itdx
title: Replace ad-hoc pin dicts with a typed pin accessor owned by the ledger
type: chore
created: '2026-12-24T06:07:14Z'
author: sofa
source: null
external_ref: sofa:quality-review:30f665fce89f619a53272189b733dbd9
links:
- type: duplicates
  target: sofa-vrbcms2qsmy5csdr
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component ledger · component level
Location: src/diwan/__init__.py:classifier_pin / project_flat_rate_pin / Ledger.accept/settle/begin_request
Observed: No type owns the pin field set or its invariants; each method navigates connection -> cursor -> row -> JSON text -> dict and re-validates keys, so a key typo defaults instead of failing and pin-format edits must be repeated at every site.
Expected: One typed representation (e.g. a `Pin`/`StepPin` dataclass with `from_row`, `routes`, `classifier_slot`, `reserve_usd`, `tokens`, `iterations`, `step_log`, `allowance`, `delivery_key`) validated on construction, plus row accessors on Ledger that return decoded records.
Evidence: Smells recorded: 'primitive obsession' — each site revalidates ad hoc: `pin.get("routes", [])`, `pin.get("classifier_slot")`, `pin.get("claim_actor") == PROJECT_ACTOR`, `pin.get("process") == "internal-intake"`, `pin.get("step") == "separate-defects"`, `pin["reserve_usd"]`, `pin[k] for k in ("tokens","iterations")`, `pin.get("allowance", 0)`, `pin.get("recovery_event")`, `stored.get("step_log")`, `json_extract(pin,'$.classifier_slot')`, `json_extract(pin,'$.delivery_key')`; 'message chain' — `json.loads(db.execute("SELECT pin FROM runs WHERE id=?", ...).fetchone()[0])` in settle and `json.loads(r["pin"])["routes"]`/`json.loads(r["pin"]).get("allowance", 0)` in begin_request, admit, defer_local_attempt and retire_local_attempt (two sites); 'deficient encapsulation' — get/usage/reserved_with_pending return raw row dicts including the encoded pin string.
Suggested change: Add a `Pin` value type with explicit fields, `decode()`/`encode()` helpers and predicate methods (is_classifier, is_flat_rate, owned_by_project); make Ledger.get/usage/reserved_with_pending return records with a decoded `pin` field; keep json_extract use confined to the schema DDL that requires it.
Impact: high · Effort: l · Confidence: medium
Check/sensor: Unit test that round-trips a pin through admit/begin_request/settle using the typed accessor and asserts an unknown key or wrong type raises rather than defaulting; grep check that `json.loads(row["pin"])` and `json_extract(pin` appear only inside the pin module/schema DDL.
Affected paths: src/diwan/__init__.py, tests/diwan/test_ledger_max_input_units.py, tests/sofa/test_ledger_wedge_sweep.py, tests/diwan/test_ledger_reported_cost.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The 'pin' is a bare dict whose magic keys are probed with `.get(...)` at ~10 sites and parsed with `json.loads`/`json_extract` at ~7 sites, each revalidating written uniqueness and routes (json_extract(pin,'$.classifier_slot') in CONCURRENCY_INDEXES, json_extract(pin,'$.delivery_key') in report, `pin['routes']`, `pin['allowance']`, `pin.get('step_log')`, `pin.get('claim_actor') == PROJECT_ACTOR`). Misspelled or unknown keys silently default, and storage-format changes leak to every caller.
Finding key: ledger-typed-pin
