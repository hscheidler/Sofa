---
schema: 1
id: sofa-tzgqqcwpr3lpzvik
title: Unvalidated numeric inputs in admit begin_request and settle can trigger raw
  errors
type: chore
created: '2026-12-24T06:39:32Z'
author: sofa
source: null
external_ref: sofa:quality-review:8fb55b658d76d630f699861039998f71
links:
- type: duplicates
  target: sofa-3ghszalzl6jifaxs
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component ledger · function level
Location: src/diwan/__init__.py:Ledger.admit / Ledger.begin_request / Ledger.settle
Observed: External numeric inputs are not normalized at a single boundary, and same-typed positional token parameters are easy to transpose.
Expected: Explicit validated input object or keyword-only named token counts and normalized positive finite limits before any transaction.
Evidence: Long method evidence and misuse-prone API note: `settle(request, receipt, actual_route, input_tokens, output_tokens)` accepts adjacent same-typed counts; admit handles token/iteration validation in a long nested flow.
Suggested change: Validate token/iteration arguments at method entry and make settle token counts keyword-only or typed.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add tests calling begin_request/settle with negative, bool, non-int, and oversized token values and asserting consistent Refused/ValueError behavior.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Token and iteration arguments are accepted positionally and validated inside long methods with ad hoc comparisons; malformed, negative, or oversized values may cause unexpected exceptions or inconsistent reservations.
Finding key: ledger-numeric-input-boundary
