---
schema: 1
id: sofa-gyhrkwipiagpqn3o
title: Context test double accepts options the real LiteLLM client does not
type: chore
created: '2026-12-22T23:40:16Z'
author: sofa
source: null
external_ref: sofa:quality-review:7530b7a1fa3b258f21edcd2930136528
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component gateway · component level
Location: tests/sofa/test_gateway_context.py:GatewayStub.infer
Observed: The test double is more permissive than the production collaborator, masking an interface mismatch in the `_completion` to `gateway.infer` call path.
Expected: The stub should mirror the real client's accepted parameters, or the real client should be changed to accept the options. At least one test should exercise `_completion` with a real `LiteLLM` instance or a strict fake that rejects unexpected kwargs.
Evidence: The test stub is `def infer(self, request, route, messages, max_output, **options): ...`; the real client in `src/sofa/gateway.py` is `LiteLLM.infer(self, request, route, messages, max_output)`. `_completion` passes `options["timeout"]` and `options["tools"]` from the bridge path.
Suggested change: Either add `**options` support to `LiteLLM.infer` and cover it, or remove `**options` from `GatewayStub` and add an integration test that drives `_completion` with the real client interface.
Impact: high · Effort: m · Confidence: high
Check/sensor: Call `_completion` with the real `LiteLLM` or a fake whose `infer` signature matches `LiteLLM.infer` and a route/source that sets `options["timeout"]`; currently the real client would raise `TypeError: infer() got an unexpected keyword argument 'timeout'`.
Affected paths: tests/sofa/test_gateway_context.py, src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

GatewayStub.infer accepts `**options`, so `_completion` tests exercise timeout/tools options without proving the real gateway client's interface supports them. The real `LiteLLM.infer` signature is `(request, route, messages, max_output)`, so a production call with `options` would raise TypeError while the stub-based tests stay green.
Finding key: gateway-stub-options-mismatch
