---
schema: 1
id: sofa-43smlzwqo2i2yasr
title: Name the gateway inference result instead of returning positional tuples
type: chore
created: '2026-12-22T23:33:11Z'
author: sofa
source: null
external_ref: sofa:quality-review:9c042441f1dcfe15216fc06bcdc1787f
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component gateway · component level
Location: src/sofa/gateway.py:LiteLLM.infer and _completion
Observed: The provider result contract is encoded only in tuple order.
Expected: A NamedTuple/dataclass such as InferenceResult and CompletionResult with named fields; callers use attribute access.
Evidence: Observations record LiteLLM.infer returning receipt, actual, *tokens, data.get('choices') and _completion returning request, tin, tout, choice['message']; tests/sofa/test_gateway_optimizer.py unpacks (receipt, actual, tin, tout) and choices positionally.
Suggested change: Introduce named result types for infer and completion, return them from the gateway client and _completion, and migrate call sites and tests to attribute access.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Update tests/sofa/test_gateway_optimizer.py to assert named fields rather than tuple unpacking; add a type/signature check that the public result is not a bare tuple.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_optimizer.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

LiteLLM.infer returns a five-element positional tuple and _completion returns a four-element positional tuple. Callers unpack by order; inserting or reordering a field silently misbinds receipt, token and message values.
Finding key: infer-tuple-contract
