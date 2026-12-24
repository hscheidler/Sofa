---
schema: 1
id: sofa-kypzox7u2qlxkyvz
title: Reduce bridge.Handler.do_POST to an HTTP adapter and move per-request state
  into a context object
type: chore
created: '2026-12-22T23:21:12Z'
author: sofa
source: null
external_ref: sofa:quality-review:5251523d089af13e5c285047b99f2792
links:
- type: duplicates
  target: sofa-z7z5av7dmzaciwet
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component gateway · component level
Location: src/sofa/gateway.py:bridge/Handler.do_POST
Observed: Seven responsibilities in one request method and an unconstrained state dictionary shared across three scopes.
Expected: Handler only translates HTTP requests and responses; a RequestContext owns used/charged/error; a service owns completion and response framing.
Evidence: do_POST enforces capability-path/turn refusal (self.path != path + '/chat/completions', state['used']), validates body size and alias, strips tools from messages, starts an SSE heartbeat thread, delegates to _completion, builds OpenAI/SSE envelopes and usage chunks, and captures state['error'] with a 400 fallback; it also sets self.response_started. The state dict {'used','charged','error'} is initialized in bridge, written by do_POST and _completion, and read by bridge's finally.
Suggested change: Introduce a RequestContext dataclass for lifecycle state and a BridgeService for completion/envelope framing; keep Handler.do_POST as a thin parse/validate/delegate/write adapter.
Impact: medium · Effort: l · Confidence: high
Check/sensor: Add handler tests for refused path, oversized body, streaming setup, and error propagation; current gateway tests do not exercise bridge.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The request handler carries path/turn refusal, body validation, message sanitization, streaming heartbeat setup, completion delegation, OpenAI/SSE envelope framing, and error capture. Lifecycle state is a bare string-keyed dict shared across bridge, do_POST, and _completion. This obscures the HTTP contract and makes response/state changes risky.
Finding key: gateway-bridge-handler-state
