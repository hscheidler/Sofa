---
schema: 1
id: sofa-nlzjo4qqrp7yrhet
title: Daily budget reset is persisted as prose and recovered by regex
type: chore
created: '2026-12-22T23:30:09Z'
author: sofa
source: null
external_ref: sofa:quality-review:b94f1fcd50c3ade7fad0d811ee3904b8
links:
- type: duplicates
  target: sofa-4knxez4jm3a7tcxv
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component gateway · class level
Location: src/sofa/gateway.py:daily_budget_reason/reset_in_reason
Observed: A durable deferral reason carries a timestamp only as formatted prose; parsing depends on exact wording and the trailing literal `Z`. A human edit, translation, truncation or timezone change makes `reset_in_reason()` return `None`.
Expected: Persist the reset epoch as a typed/structured value (or a stable machine-readable suffix) and parse that; keep the prose for operators only.
Evidence: `daily_budget_reason` returns `"...free daily budget exhausted; resets " + datetime...strftime("%Y-%m-%dT%H:%M:%SZ")`. `reset_in_reason` uses `re.search(r"resets (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)Z\b", reason or "")` and `datetime.strptime(m[1], "%Y-%m-%dT%H:%M:%S")`. The reset epoch has no structured field, version or stable machine-readable contract.
Suggested change: Replace the prose-embedded timestamp with a structured reset field in the deferral record, or introduce a dedicated serialization/deserialization pair with a versioned, machine-readable format.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add a round-trip test for `daily_budget_reason` -> `reset_in_reason` and a test that changing human-readable prose around the reset does not lose the reset. Static check: `grep -n 'resets \\d\|daily_budget_reason\|reset_in_reason' src/sofa/gateway.py`.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`daily_budget_reason()` encodes the reset instant into a human-readable deferral string, and `reset_in_reason()` recovers it with a regex over that prose. This is the durable format consumed after the reason is stored by the ledger; any wording, timezone or truncation change silently loses the reset time.
Finding key: budget-reset-reason-format
