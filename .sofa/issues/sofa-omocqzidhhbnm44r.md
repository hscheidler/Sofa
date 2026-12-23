---
schema: 1
id: sofa-omocqzidhhbnm44r
title: Make json_body distinguish malformed JSON from a JSON string result
type: chore
created: '2026-12-22T23:14:26Z'
author: sofa
source: null
external_ref: sofa:quality-review:6a89e64cd8aa0de4e6b21a555ca21352
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component gateway · component level
Location: src/sofa/gateway.py:json_body
Observed: A malformed response can be treated as a successful string result by a caller that expects a decoded body.
Expected: Malformed JSON raises a named refusal/error or returns a typed result; only valid JSON produces a successful value.
Evidence: `json_body` returns `json.loads(raw)` on success and `raw.decode('utf-8', errors='backslashreplace')` on failure; both are plain strings.
Suggested change: Raise `Refused` on decode failure, or return a result object/sentinel; keep any fallback explicit at the single call site that needs it.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add a unit test that `json_body(b'not json')` raises or returns a sentinel, and a test that a genuine JSON string body is distinguished from that failure.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`json_body` returns a plain string both for a valid JSON string payload and for a parse failure, so callers cannot tell success from an invalid upstream body.
Finding key: gateway-json-body-fallback-ambiguity
