---
schema: 1
id: sofa-5031af2674cbbe0813f4aaddf7fa9ffc
title: Every outbound HTTP call constructs a fresh urllib opener in local_json
type: task
created: '2026-12-23T16:39:58Z'
author: sofa
source: null
external_ref: sofa:task:sofa-5031af2674cbbe0813f4aaddf7fa9ffc
links:
- type: parent-child
  target: sofa-zbqgq3sbajrpb6c3
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component gateway · function level
Location: src/sofa/gateway.py:local_json
Observed: build_opener() and its handler construction run once per HTTP request.
Expected: The stateless opener is built once (module-level or lazily cached) and reused; per-request overhead on the inference path is limited to the Request and the connection.
Evidence: `with build_opener(ProxyHandler({}), _NoRedirect()).open(request, timeout=timeout) as response:` inside local_json, which is the shared transport for LiteLLM.infer, LiteLLM.health, Langfuse.publish and external callers such as the forge merge comment call; LiteLLM.reported_costs comment shows concurrent completions run through the same gateway.
Suggested change: Create the opener once (module-level `_OPENER = build_opener(ProxyHandler({}), _NoRedirect())` or a lazily initialised cached function) and reuse it inside local_json; note in a comment that connection reuse is not provided by urllib and would need a separate measured change. Tests that patch `gateway.build_opener` can patch the cache factory instead.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: New unit test in tests/sofa/test_gateway_local_json.py that patches `gateway.build_opener` with a counting stub, issues N local_json calls, and asserts the builder ran at most once; existing GatewayLocalJsonTests and GatewayLocalJsonTransportTests must stay green.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_local_json.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

local_json builds a new opener (ProxyHandler({}) plus _NoRedirect()) on every invocation. That is the single funnel for all gateway traffic: LiteLLM.infer for each inference, LiteLLM.health and /key/info, Langfuse.publish batches, and every other component that calls gateway.local_json. The opener's handler list is configuration, not per-request state, so reconstructing it per call is avoidable work on the request path and also prevents any shared handler-side reuse. Separately, urllib still opens a new TCP connection per call, so per-inference transport cost is dominated by connect/handshake; that part is not fixable by caching the opener alone and should be measured before any larger change.
Finding key: gateway-opener-per-call

Pinned intake evidence: {"expected":"The stateless opener is built once (module-level or lazily cached) and reused; per-request overhead on the inference path is limited to the Request and the connection.","location":"src/sofa/gateway.py:local_json","observed":"build_opener() and its handler construction run once per HTTP request.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"local_json builds a new opener (ProxyHandler({}) plus _NoRedirect()) on every invocation. That is the single funnel for all gateway traffic: LiteLLM.infer for each inference, LiteLLM.health and /key/info, Langfuse.publish batches, and every other component that calls gateway.local_json. The opener's handler list is configuration, not per-request state, so reconstructing it per call is avoidable work on the request path and also prevents any shared handler-side reuse. Separately, urllib still opens a new TCP connection per call, so per-inference transport cost is dominated by connect/handshake; that part is not fixable by caching the opener alone and should be measured before any larger change.","sensor":"New unit test in tests/sofa/test_gateway_local_json.py that patches `gateway.build_opener` with a counting stub, issues N local_json calls, and asserts the builder ran at most once; existing GatewayLocalJsonTests and GatewayLocalJsonTransportTests must stay green."}
