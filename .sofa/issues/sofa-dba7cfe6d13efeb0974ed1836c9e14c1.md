---
schema: 1
id: sofa-dba7cfe6d13efeb0974ed1836c9e14c1
title: Bound HTTP response bodies read by gateway clients
type: task
created: '2026-12-23T17:08:07Z'
author: sofa
source: null
external_ref: sofa:task:sofa-dba7cfe6d13efeb0974ed1836c9e14c1
links:
- type: parent-child
  target: sofa-d7pc657wzucpvpw6
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component gateway · class level
Location: src/sofa/gateway.py:local_json
Observed: No maximum body size is enforced before allocation/parsing; the error path stores the complete body.
Expected: Cap reads (e.g., read(MAX+1)), reject/raise Refused when over the limit, and bound stored error bodies; avoid holding an unbounded raw response.
Evidence: `raw = response.read()`; in the HTTPError branch `exc.body = exc.read()`; in `src/sofa/provider_budget.py:remaining` `json.loads(response.read().decode('utf-8'))`. `daily_budget_reset` only bounds its fallback read to 65536 and then parses the previously unbounded `exc.body`.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Extend tests/sofa/test_gateway_local_json.py with a fake response whose read(limit) reports more than the cap and assert a named refusal; run `python -m unittest tests.sofa.test_gateway_local_json`.
Affected paths: src/sofa/gateway.py, src/sofa/provider_budget.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

local_json reads success and HTTPError bodies with unbounded response.read(), and provider_budget.remaining likewise decodes the full OpenRouter body before parsing. A large or malformed upstream response can exhaust memory and retains the whole body in exc.body. Read with a cap and refuse oversized bodies consistently.
Finding key: gateway-unbounded-http-read

Pinned intake evidence: {"expected":"Cap reads (e.g., read(MAX+1)), reject/raise Refused when over the limit, and bound stored error bodies; avoid holding an unbounded raw response.","location":"src/sofa/gateway.py:local_json","observed":"No maximum body size is enforced before allocation/parsing; the error path stores the complete body.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"local_json reads success and HTTPError bodies with unbounded response.read(), and provider_budget.remaining likewise decodes the full OpenRouter body before parsing. A large or malformed upstream response can exhaust memory and retains the whole body in exc.body. Read with a cap and refuse oversized bodies consistently.","sensor":"Extend tests/sofa/test_gateway_local_json.py with a fake response whose read(limit) reports more than the cap and assert a named refusal; run `python -m unittest tests.sofa.test_gateway_local_json`."}
