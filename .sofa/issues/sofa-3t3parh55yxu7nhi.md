---
schema: 1
id: sofa-3t3parh55yxu7nhi
title: Separate HTTP bridge, provider client, budget policy, compaction, validation,
  and telemetry from gateway.py
type: chore
created: '2026-12-22T23:17:30Z'
author: sofa
source: null
external_ref: sofa:quality-review:506ba62a7dadf9088a0896ec69006c50
links:
- type: duplicates
  target: sofa-fs7qpeyakk7all3t
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component gateway · component level
Location: src/sofa/gateway.py:module
Observed: At least five unrelated reasons to edit one module: HTTP framing, provider transport, spend policy, context accounting, schema validation, and telemetry.
Expected: Modules with one change driver each: gateway_bridge (HTTP/SSE), gateway_client (LiteLLM transport), gateway_budget (free-tier policy), gateway_context (compaction/accounting), gateway_schema (final-answer validation), and gateway_telemetry (Langfuse).
Evidence: The module hosts bridge/Handler/Server/SSE heartbeat, LiteLLM.health/.infer and spend-DB reconciliation, next_utc_midnight/daily_budget_reset/daily_budget_reason/reset_in_reason, research_margin/research_reserve/compact_research/_drop_oldest_blurb_line/_shrink_latest_round/token_estimate, _shape/answer_problem/TOOL_MARKUP, and Langfuse.publish across roughly 27 top-level definitions.
Suggested change: Extract the bridge server, LiteLLM client, budget policy, research-context compaction, final-answer validation, and telemetry into sibling modules; keep gateway.py as the bridge-facing facade.
Impact: high · Effort: l · Confidence: high
Check/sensor: Add a structural guard test asserting bridge server and Langfuse live outside sofa.gateway; run python -m unittest discover -s tests/sofa -p 'test_gateway_*.py'.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_context.py, tests/sofa/test_gateway_local_json.py, tests/sofa/test_gateway_optimizer.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The module docstring scopes gateway.py to the trusted side of a one-turn bridge, but the file also owns the bridge HTTP/SSE server, LiteLLM transport and spend reconciliation, free-tier budget policy, research-context compaction, final-answer schema checking, and Langfuse publishing. A budget-window change and a streaming-envelope change currently collide in one file.
Finding key: gateway-module-big-ball-of-mud
