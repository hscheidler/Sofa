---
schema: 1
id: sofa-efkncu4mpyydgyxe
title: Move LiteLLM spend-database schema out of gateway into ledger/store
type: chore
created: '2026-12-22T23:14:58Z'
author: sofa
source: null
external_ref: sofa:quality-review:e43e0aac32373febc37173f41ebf4793
links:
- type: duplicates
  target: sofa-b6xwfwfvwrzsy6vt
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component gateway · component level
Location: src/sofa/gateway.py:LiteLLM.health / LiteLLM.infer
Observed: A table or column rename breaks gateway readiness and settlement with raw SQL errors rather than a contract error, and the gateway must be edited for changes owned by the spend store.
Expected: Gateway asks a ledger/store adapter for spend rows; raw SQL and the table schema live with the spend database owner.
Evidence: `health` runs `SELECT request_id, model_id, prompt_tokens, completion_tokens FROM "LiteLLM_SpendLogs" LIMIT 0`; `infer` runs `SELECT model_id, prompt_tokens, completion_tokens FROM "LiteLLM_SpendLogs" WHERE request_id=%s`.
Suggested change: Introduce a spend-reader interface on the injected DB/ledger object and replace the two raw queries with named adapter methods.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Test with a fake spend reader exposing only the adapter API; assert `LiteLLM.health`/`infer` do not issue SQL containing `LiteLLM_SpendLogs` and still return readiness/settlement results.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The gateway embeds the spend database's internal table and column names in two methods, coupling provider health and inference to another component's persistence layout.
Finding key: gateway-spend-sql-coupling
