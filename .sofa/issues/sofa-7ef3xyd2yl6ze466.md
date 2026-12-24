---
schema: 1
id: sofa-7ef3xyd2yl6ze466
title: Centralise the pin format with a typed decoder/validator
type: chore
created: '2026-12-24T06:14:55Z'
author: sofa
source: null
external_ref: sofa:quality-review:608c3e4bf3110079b18e0423677abc9e
links:
- type: duplicates
  target: sofa-vrbcms2qsmy5csdr
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component ledger · class level
Location: src/diwan/__init__.py:Ledger.settle/begin_request/admit/retire_local_attempt; classifier_pin/project_flat_rate_pin
Observed: Every caller decodes and interprets the same JSON structure independently and only some sites tolerate malformed data.
Expected: One typed pin representation or accessor owns parsing, defaults, validation, and malformed-data behavior; callers never decode pin strings.
Evidence: Files contain repeated `json.loads(..., pin)` and `json.loads(row['pin'])`; classifier_pin/project_flat_rate_pin inspect keys such as routes, classifier_slot, claim_actor, process, step, allowance; SQL uses json_extract(pin,'$.classifier_slot') and delivery_key; tests seed pin JSON directly.
Impact: high · Effort: l · Confidence: high
Check/sensor: Run pin-focused tests plus add tests for malformed/unknown pin fields at admission, settle, retire_local_attempt, and report; use rg 'json.loads.*pin|json_extract\(pin' to show the accessor is the only site.
Affected paths: src/diwan/__init__.py, src/sofa/report.py, tests/diwan/test_ledger_prior_runs.py, tests/sofa/test_ledger_wedge_sweep.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Pin JSON shape is repeatedly parsed and validated ad hoc in ledger methods and external readers. Introduce one pin accessor/decoder with documented optional and required fields, rejecting unknown or malformed data consistently. This prevents silent misclassification and broken recovery/admission after format changes.
Finding key: ledger-pin-format-owner
