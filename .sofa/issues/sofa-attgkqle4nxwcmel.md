---
schema: 1
id: sofa-attgkqle4nxwcmel
title: Centralise the pin shape so tests and callers stop mutating raw JSON
type: chore
created: '2026-12-24T06:29:00Z'
author: sofa
source: null
external_ref: sofa:quality-review:4dec6c0ac27ed772065c67e760b073e3
links:
- type: duplicates
  target: sofa-vrbcms2qsmy5csdr
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component ledger · component level
Location: src/diwan/__init__.py:Ledger.settle
Observed: Pin field names and encoding are re-encoded at every read/write site and in tests; unknown keys silently default.
Expected: A single typed pin accessor (e.g. Ledger.pin(run) -> normalized dict with defaults, plus a test helper to write a malformed pin) owns the field set and encoding, so tests mutate through it and behaviour assertions do not depend on the JSON column format.
Evidence: tests/sofa/test_ledger_wedge_sweep.py:test_a_malformed_pin_member_does_not_crash_or_wedge_the_sweep runs db.execute('SELECT pin FROM runs WHERE id=?'), json.loads, mutates stored['item']/['family'] and UPDATEs the column; Ledger itself decodes pins at ~7 sites (begin_request, admit, defer_local_attempt, retire_local_attempt x2, settle) with ad-hoc json.loads.
Suggested change: Introduce a small Pin value object (parse/encode, attribute access with explicit defaults) used by all ledger decode sites, and expose a test-only malformed-pin writer; migrate the wedge-sweep test to it.
Impact: medium · Effort: l · Confidence: medium
Check/sensor: unittest tests/diwan/test_ledger_prior_runs.py tests/sofa/test_ledger_wedge_sweep.py
Affected paths: src/diwan/__init__.py, tests/sofa/test_ledger_wedge_sweep.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Callers and tests reach into the stored pin JSON directly (json.loads of runs.pin, UPDATE runs SET pin=?). That dependency on the encoded column format is what makes tests such as the malformed-pin wedge case and the settle identity checks need to know storage layout; a typed accessor would let tests assert behaviour rather than bytes.
Finding key: ledger-pin-shape-no-accessor
