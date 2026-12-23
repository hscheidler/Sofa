---
schema: 1
id: sofa-cyqnah7m456b5afk
title: Move spend-DB reconciliation and provider switches behind a spend-store/provider-policy
  boundary
type: chore
created: '2026-12-22T23:19:10Z'
author: sofa
source: null
external_ref: sofa:quality-review:c90aa706000231818319e7c03d59f436
links:
- type: duplicates
  target: sofa-b6xwfwfvwrzsy6vt
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component gateway · component level
Location: src/sofa/gateway.py:LiteLLM.health and LiteLLM.infer
Observed: The HTTP client encodes another component's storage schema and provider-specific identity rules, and a new provider requires editing multiple conditional sites.
Expected: A SpendStore port owns the spend-table contract and provider-specific requirements live on route data or small policy objects, not scattered string switches in the transport client.
Evidence: health executes SELECT request_id, model_id, prompt_tokens, completion_tokens FROM "LiteLLM_SpendLogs" LIMIT 0. infer executes SELECT model_id, prompt_tokens, completion_tokens FROM "LiteLLM_SpendLogs" WHERE request_id=%s. health and infer branch on route['provider'] == 'copilot'; _completion branches on route['provider'] != 'strata'.
Suggested change: Introduce a SpendStore interface for schema/receipt checks and a provider-policy object or route fields for copilot/strata-specific requirements; inject them into LiteLLM instead of embedding SQL and string switches.
Impact: high · Effort: l · Confidence: high
Check/sensor: Add a fake SpendStore contract test and a new-provider route test; existing python -m unittest discover -s tests/sofa -p 'test_gateway_optimizer.py' must stay green.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_optimizer.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Gateway transport currently knows the ledger/provider spend table schema and provider identities. It validates readiness by probing LiteLLM_SpendLogs directly, reconciles receipts with another raw SELECT, and branches on provider string literals in several methods. A spend-schema or provider-policy change therefore edits transport code in multiple places.
Finding key: gateway-spend-db-coupling
