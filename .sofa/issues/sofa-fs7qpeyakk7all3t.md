---
schema: 1
id: sofa-fs7qpeyakk7all3t
title: Split gateway.py's unrelated concerns into focused modules
type: chore
created: '2026-12-22T23:24:02Z'
author: sofa
source: null
external_ref: sofa:quality-review:9a4c894617ef34e0ff2ab12a8f3da8e1
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component gateway · component level
Location: src/sofa/gateway.py:module
Observed: Multiple independent responsibilities and change drivers live in one module.
Expected: Separate modules for bridge serving, provider transport, budget policy, research context, schema validation, and telemetry, with explicit ownership boundaries.
Evidence: The module docstring scopes it to 'the trusted side of a one-turn OpenCode bridge', yet the file defines bridge/Handler/Server, LiteLLM.health/.infer, next_utc_midnight/daily_budget_reset/daily_budget_reason/reset_in_reason, research_margin/research_reserve/compact_research/_drop_oldest_blurb_line/_shrink_latest_round, _shape/answer_problem, and Langfuse.publish across roughly 27 top-level definitions.
Suggested change: Extract bridge/Server, LiteLLM client, budget/reset policy, research compaction, schema validation, and Langfuse into modules; keep gateway.py as a thin facade or remove it.
Impact: high · Effort: xl · Confidence: high
Check/sensor: python -m unittest discover -s tests/sofa -p 'test_gateway*.py' must stay green after extraction; add an import-boundary check that each extracted module imports only its own layer.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

gateway.py is a large module scoped to a one-turn bridge but owns HTTP/SSE serving, LiteLLM transport, free-tier budget policy, research compaction, answer-schema validation, and telemetry. Unrelated change axes share one file and one public surface; a budget-window change and a streaming-envelope change touch disjoint regions of the same module.
Finding key: gateway-module-split
