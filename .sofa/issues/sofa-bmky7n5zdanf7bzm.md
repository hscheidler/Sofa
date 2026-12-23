---
schema: 1
id: sofa-bmky7n5zdanf7bzm
title: Unify the gateway client infer contract with _completion's keyword options
type: chore
created: '2026-12-22T23:31:35Z'
author: sofa
source: null
external_ref: sofa:quality-review:b2209fb471758b3a22432f79bdade05f
links:
- type: duplicates
  target: sofa-gyhrkwipiagpqn3o
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component gateway · component level
Location: src/sofa/gateway.py:_completion and LiteLLM.infer
Observed: Two collaborating gateway implementations expose different callable contracts; only the test double matches the caller.
Expected: One explicit GatewayClient protocol with keyword-only timeout/tools (or an options object), implemented by LiteLLM and every test double.
Evidence: In src/sofa/gateway.py, _completion adds options['timeout'] and options['tools'] and calls gateway.infer(request, route, messages, output, **options); the in-module LiteLLM.infer is declared (request, route, messages, max_output) with no keyword options. tests/sofa/test_gateway_context.py GatewayStub.infer accepts **options.
Suggested change: Define a GatewayClient protocol or shared options type, make LiteLLM.infer accept the same keyword options _completion sends, and update test doubles to implement the declared contract.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Add a test that drives _completion with source set (or research tools enabled) using gateway.LiteLLM and a mocked local_json; it must not raise TypeError and must include timeout/tools in the posted payload/options.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_context.py, tests/sofa/test_gateway_optimizer.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The bridge passes timeout/tools keywords to a gateway client whose concrete LiteLLM.infer signature does not accept them. A real client in the research or timeout path raises TypeError, while the test double accepts **options and hides the mismatch.
Finding key: gateway-infer-options-contract
