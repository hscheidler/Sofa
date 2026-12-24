---
schema: 1
id: sofa-2jhxfummpczobqlu
title: Close methods return raw rows and raise string-matched Refused messages, forcing
  consumers to parse text to branch
type: chore
created: '2026-12-24T06:23:08Z'
author: sofa
source: null
external_ref: sofa:quality-review:016bd7e3baa007e9b38c484bbc4dd16b
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component ledger · component level
Location: src/diwan/__init__.py:HardLimit / CorrectionLimit / Ledger.settle / Ledger.admit
Observed: Refusal kind is encoded in a prose message; the documented subclasses carry no consumer-visible contract.
Expected: Typed refusal outcomes (distinct exception subclasses or a reason enum) for budget exhaustion, usage mismatch, state conflict, and a settle signature that prevents token transposition (keyword-only or a Usage record).
Evidence: `HardLimit(Refused)` and `CorrectionLimit(Refused)` are raised for budget and correction caps, while state conflicts and usage mismatches raise plain `Refused`; consumers and tests branch on fragments such as "request exceeds step reservation", "unexpected identity or usage", "conflicting receipt replay" (tests/diwan/test_ledger_max_input_units.py, test_ledger_max_output_units.py, test_ledger_reported_cost.py). `settle(request, receipt, actual_route, input_tokens, output_tokens)` takes adjacent same-typed positional token counts.
Suggested change: Give each refusal kind a distinct exception type (or a `reason` attribute) and accept settle usage as a keyword-only or named record; keep the current message text for compatibility while consumers migrate to typed checks.
Impact: medium · Effort: m · Confidence: low
Check/sensor: tests/diwan/test_ledger_max_output_units.py (assertRaisesRegex on the message) — convert to typed assertions; a caller test that catches one refusal kind and not another.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Consumers distinguish admission refusals, budget exhaustion and usage mismatches by matching exception message substrings, and read state via raw row dicts. That makes the API unpredictable to consume and fragile against message edits.
Finding key: refused-kind-encoded-in-message
