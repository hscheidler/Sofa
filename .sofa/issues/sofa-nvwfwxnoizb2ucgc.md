---
schema: 1
id: sofa-nvwfwxnoizb2ucgc
title: Align _completion gateway call options with LiteLLM.infer signature
type: chore
created: '2026-12-22T23:11:19Z'
author: sofa
source: null
external_ref: sofa:quality-review:81a18a1798d81d480b020e7659cc7182
links:
- type: duplicates
  target: sofa-gyhrkwipiagpqn3o
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component gateway · component level
Location: src/sofa/gateway.py:_completion -> LiteLLM.infer
Observed: A real LiteLLM-backed call that supplies timeout or research tools can raise TypeError, while the context tests pass because the stub swallows extra kwargs.
Expected: LiteLLM.infer and test doubles expose one declared interface: either accept and honor timeout/tools, or make those explicit parameters on separate methods.
Evidence: The component smell record shows `_completion` calls `gateway.infer(..., **options)` with `options['timeout']` and `options['tools']`, while the same-module client is declared `LiteLLM.infer(self, request, route, messages, max_output)` and accepts no keyword options. `tests/sofa/test_gateway_context.py:GatewayStub.infer` accepts `**options`, which hides the mismatch.
Suggested change: Define one gateway adapter protocol, add `**options` handling or explicit timeout/tools parameters to LiteLLM.infer, and replace GatewayStub with a fake whose signature matches the production adapter.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Add a test comparing `inspect.signature(gateway.LiteLLM.infer)` against the keys `_completion` passes, or run `_completion` with a signature-faithful LiteLLM fake and assert no TypeError.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_context.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The production gateway adapter and the stub used by tests disagree on the callable contract, so the research/timed path can fail only outside tests. Make the adapter interface explicit and use a signature-faithful fake in the context tests.
Finding key: gateway-infer-options-mismatch
