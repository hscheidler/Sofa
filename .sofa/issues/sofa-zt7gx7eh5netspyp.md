---
schema: 1
id: sofa-zt7gx7eh5netspyp
title: Use one _window_size calculation throughout _completion
type: chore
created: '2026-12-22T23:19:47Z'
author: sofa
source: null
external_ref: sofa:quality-review:6f44b0dd1be4520cc394c07b27b2a28a
links:
- type: duplicates
  target: sofa-sfwjctutw4na4sku
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component gateway · component level
Location: src/sofa/gateway.py:_completion vs _window_size
Observed: Two different accounting formulas for one measurement; the first is source-dependent and can differ from the second for the same messages.
Expected: A single source-independent _window_size used for every admission and compaction check.
Evidence: _window_size is documented as the request window cost (serialized size in tokens plus reserved output). _completion computes the first check as sum(len((m['content'] if source is None else json.dumps(m)).encode()) + 64 for m in messages) + 64 and the post-compaction check as sum(len(json.dumps(m).encode()) + 64 for m in messages) + 64.
Suggested change: Route both checks through _window_size(messages, output) or one helper that always serializes json.dumps(message); remove the content-only shortcut.
Impact: high · Effort: s · Confidence: high
Check/sensor: Unit test _window_size and _completion at the threshold with source None and non-None; python -m unittest discover -s tests/sofa -p 'test_gateway_context.py' must stay green.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_context.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_window_size is documented as the single request-window cost function, but _completion bypasses it with two inline formulas that differ. The first check uses content-only serialization when source is None; the post-compaction check always serializes the full message. Booking and compaction can therefore measure different request sizes.
Finding key: gateway-window-size-duplication
