---
schema: 1
id: sofa-qm2dqhzjbmqv3v7u
title: Split bridge request handling and encapsulate per-request state
type: chore
created: '2026-12-22T23:13:15Z'
author: sofa
source: null
external_ref: sofa:quality-review:2e701a714f6deeebe7a9ea5a5a6be280
links:
- type: duplicates
  target: sofa-qdgk5exry2smkibx
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component gateway · component level
Location: src/sofa/gateway.py:bridge.Handler.do_POST
Observed: A provider error or failure after response start is represented by unconstrained shared-dict keys rather than an explicit request outcome, so callers and tests cannot distinguish validation, streaming, and completion failures reliably.
Expected: A request object owns used/charged/error/response_started transitions; validation, streaming, provider delegation, and response framing are separable units with explicit outcomes.
Evidence: `do_POST` performs turn-reuse refusal, body/alias validation, tool-stripping message sanitization, SSE heartbeat thread setup, `_completion` delegation, OpenAI/SSE response framing, and error capture into `state['error']`; `bridge` shares `state = {'used': False, 'charged': False, 'error': None}` across nested scopes, and `self.response_started` is informal per-request state.
Suggested change: Extract a per-request state object and split `do_POST` into validation, streaming setup, completion delegation, and response framing functions; have `bridge` propagate an explicit outcome rather than a shared error key.
Impact: high · Effort: l · Confidence: high
Check/sensor: Add focused bridge tests for reused turn, invalid body, streaming success, and provider error after headers; assert the request-state transitions and error type without driving the full provider loop.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_context.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The bridge request path mixes validation, streaming, provider delegation, response framing, and mutable lifecycle state, making failure modes hard to classify and test.
Finding key: gateway-bridge-state-and-request-path
