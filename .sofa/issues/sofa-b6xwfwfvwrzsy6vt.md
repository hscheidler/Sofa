---
schema: 1
id: sofa-b6xwfwfvwrzsy6vt
title: Move LiteLLM_SpendLogs schema knowledge behind a spend-log adapter
type: chore
created: '2026-12-22T23:25:38Z'
author: sofa
source: null
external_ref: sofa:quality-review:45d8e67d80624c9db60b9972ba301e3b
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component gateway · component level
Location: src/sofa/gateway.py:LiteLLM.health / LiteLLM.infer
Observed: The same table/column shape is duplicated across two methods; row-shape checks couple the gateway to ledger storage.
Expected: A SpendLog adapter owns schema readiness and receipt lookup; LiteLLM calls typed methods.
Evidence: health runs SELECT request_id, model_id, prompt_tokens, completion_tokens FROM "LiteLLM_SpendLogs" LIMIT 0; infer runs SELECT model_id, prompt_tokens, completion_tokens FROM "LiteLLM_SpendLogs" WHERE request_id=%s.
Suggested change: Extract SpendLogDB with ensure_schema() and receipt(request_id); inject it into LiteLLM.
Impact: high · Effort: m · Confidence: high
Check/sensor: Add unit tests for the adapter with a fake cursor; assert LiteLLM.health/infer no longer contain SQL literals via grep -R "LiteLLM_SpendLogs" src/sofa/gateway.py (should be adapter-only or empty).
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

LiteLLM.health and LiteLLM.infer embed raw SQL against the proxy's internal spend table, so the gateway client knows the ledger/store persistence schema in two places. A table or column rename breaks the inbound HTTP client.
Finding key: spendlog-adapter
