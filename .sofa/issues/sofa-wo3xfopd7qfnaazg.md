---
schema: 1
id: sofa-wo3xfopd7qfnaazg
title: Bound the amount of attacker-influenced data the ledger parses and persists
  (pin JSON, error text, receipt/actual JSON, request rows)
type: chore
created: '2026-12-24T06:44:32Z'
author: sofa
source: null
external_ref: sofa:quality-review:bcd00990e7b1070fa4a440ae212f2f58
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component ledger · class level
Location: src/diwan/__init__.py:decode_prior_runs / Ledger.admit / Ledger.settle / Ledger.retire_local_attempt
Observed: Unbounded, unvalidated pin and receipt JSON is persisted and repeatedly re-parsed; malformed members are handled ad hoc per call site.
Expected: One typed pin record with length and type validation at admission, capped receipt payloads at settle, and a single decoder reused by admit/settle/retire/prior_runs.
Evidence: `decode_prior_runs` does `json.loads(row["pin"])` per row across up to 8 rows per query; the object-responsibility observation 'primitive obsession' lists ~12 ad-hoc `pin.get(...)`/`pin[...]`/`json_extract(pin,...)` sites with no type validating the field set; the 'message chain' observation shows `json.loads(db.execute("SELECT pin FROM runs WHERE id=?").fetchone()[0])` repeated at ~7 sites. `test_a_malformed_pin_member_does_not_crash_or_wedge_the_sweep` (test_ledger_wedge_sweep.py) confirms malformed pin members reach the sweep unvalidated. There is no size or type bound on stored pin, receipt or actual JSON in the supplied module.
Suggested change: Introduce a Pin/Reservation value type (or a `decode_pin`/`validate_pin` pair) that enforces required fields, types and a size cap at admit; store and re-read through it; cap settle's receipt/actual JSON length and reject oversize input.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: A test that admits a pin with a multi-megabyte or wrong-typed field and asserts Refused/ValueError at admission, plus a test asserting one decoder is used (e.g. patching json.loads count or the typed accessor).
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Pins are attacker-influenced in the sense that they carry model route options, step_log references and free-form metadata that the ledger json.loads on admission, settlement, retirement and prior-run decoding (`decode_prior_runs`, `json.loads(row['pin'])`, `json.loads(q['pin'])`). `retire_local_attempt` additionally reads and trims a worker transcript and manufactures error_class text; `MAX_ERROR_CHARS` bounds text the ledger did not produce. Nothing in the module caps the size of the pin JSON, the receipt/actual JSON, the number of routed entries, or the model names stored in `requests`, and every report/usage read materialises full rows. A malformed or oversized pin is parsed repeatedly (admit, settle, retire, prior_runs, reserved_with_pending consumers), so a single large pin is re-decoded on every sweep and can be amplified in memory. Fix: validate pin shape and length at admission (reject oversized/non-dict pins), cap receipt/actual payload sizes at settle, and provide one typed, bounded pin decoder.
Finding key: ledger-unbounded-pin-parse
