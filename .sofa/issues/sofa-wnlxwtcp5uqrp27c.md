---
schema: 1
id: sofa-wnlxwtcp5uqrp27c
title: Represent budget reset as a typed value instead of prose parsed by regex
type: chore
created: '2026-12-22T23:27:04Z'
author: sofa
source: null
external_ref: sofa:quality-review:8499d5479b5673e92509e1e97060fe56
links:
- type: duplicates
  target: sofa-4knxez4jm3a7tcxv
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component gateway · component level
Location: src/sofa/gateway.py:daily_budget_reason / reset_in_reason
Observed: A single temporal value is encoded into and decoded from display prose.
Expected: A Deferral object or typed reason carrying reset_epoch; render prose only at the display boundary.
Evidence: daily_budget_reason returns '... free daily budget exhausted; resets ' + datetime.fromtimestamp(reset, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'); reset_in_reason uses re.search(r"resets (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)Z\b", reason) and datetime.strptime.
Suggested change: Return a structured reason/reset pair from the budget path; keep daily_budget_reason as a formatter and remove reset_in_reason's regex parsing.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add a round-trip test for arbitrary reset values and a malformed reason; run python -m unittest tests.sofa.test_gateway_local_json plus the new budget test.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

daily_budget_reason writes the reset epoch into a human-readable string; reset_in_reason recovers it with a regex and strptime. The format is the only contract between writer and parser, so a wording or timezone change silently loses the reset.
Finding key: budget-reset-typed
