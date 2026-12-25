---
schema: 1
id: sofa-dwi2yr6u3txttttt
title: Cap HTTP response and error-body reads before parsing upstream data
type: chore
created: '2026-12-22T23:56:47Z'
author: sofa
source: null
external_ref: sofa:quality-review:24a79bae72475edc43f1433b91f3efb7
links:
- type: duplicates
  target: sofa-d7pc657wzucpvpw6
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component gateway · function level
Location: src/sofa/gateway.py:local_json
Observed: No maximum response size on the success path or on stored HTTPError bodies; the 65536-byte cap can be skipped exactly when local_json populated the body.
Expected: A named maximum response size enforced by bounded reads before JSON decode, with error bodies truncated to the parser cap and oversized responses refused rather than fully allocated.
Evidence: local_json uses `raw = response.read()` and on HTTPError does `exc.body = exc.read()` with no cap. daily_budget_reset does `raw = getattr(exc, "body", None)` first, so its `exc.read(65536)` limit only applies when body was not pre-read. provider_budget.remaining does `json.loads(response.read().decode("utf-8"))` with no limit.
Suggested change: Introduce a shared bounded read helper (e.g. read up to a named MAX_RESPONSE_BYTES with refusal on overflow), use it for both success and HTTPError bodies, store only the capped error prefix, and route daily_budget_reset through the same capped body.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add tests using FakeResponse to return bodies above the configured maximum for local_json and provider_budget.remaining, asserting Refused/oversize failure; also assert daily_budget_reset parses at most 65536 bytes when exc.body is pre-populated.
Affected paths: src/sofa/gateway.py, src/sofa/provider_budget.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

gateway.local_json buffers full success and HTTP error bodies without a size limit, and daily_budget_reset's 65536-byte read cap is bypassed when local_json has already populated exc.body. provider_budget.remaining also decodes the full response without a bound. A large or adversarial upstream/proxy response can force unbounded allocation before JSON parsing, and the error-body truncation contract is inconsistent.
Finding key: gateway-unbounded-http-bodies
