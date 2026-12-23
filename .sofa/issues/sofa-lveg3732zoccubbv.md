---
schema: 1
id: sofa-lveg3732zoccubbv
title: Carry budget reset as a typed value instead of parsing the reason string
type: chore
created: '2026-12-22T23:13:51Z'
author: sofa
source: null
external_ref: sofa:quality-review:41d780c897bc77a64ad13c0b817c3ef9
links:
- type: duplicates
  target: sofa-nlzjo4qqrp7yrhet
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component gateway · component level
Location: src/sofa/gateway.py:daily_budget_reason / reset_in_reason
Observed: A wording or format change silently makes `reset_in_reason` return None, even though the reset time was known when the deferral was created.
Expected: The reset instant travels as a structured field or exception attribute; the reason string is display-only and never parsed for state.
Evidence: `daily_budget_reason` formats the reset as `... resets %Y-%m-%dT%H:%M:%SZ`; `reset_in_reason` recovers it with `re.search(r'resets (\d{4}-... )Z', reason)` plus `strptime`.
Suggested change: Add a typed reset carrier (for example a small budget-refusal object or exception attribute) and have `daily_budget_reason` render from it without parsing prose back into time.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Unit test `reset_in_reason(daily_budget_reason(reset)) == reset`, then change the display phrase and assert the reset is still recoverable from the structured value.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The reset instant is stored inside human-readable prose and recovered with a regex, so display wording is a load-bearing interface between budget writer and reader.
Finding key: gateway-budget-reset-prose-parse
