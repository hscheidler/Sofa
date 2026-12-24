---
schema: 1
id: sofa-ifzgd2mpm6hpw6nb
title: Use one request-window accounting formula before booking
type: chore
created: '2026-12-22T23:11:54Z'
author: sofa
source: null
external_ref: sofa:quality-review:5eec20cba2ba5835ea9e095d7cd272b2
links:
- type: duplicates
  target: sofa-sfwjctutw4na4sku
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component gateway · component level
Location: src/sofa/gateway.py:_completion
Observed: With `source is None`, the first formula counts only message content, while the later formula serializes full message dictionaries; role/tool metadata can be omitted from the admission bound but included later.
Expected: Admission, compaction, and booking use the same `_window_size`/`token_estimate` computation on the same serialized request.
Evidence: The first admission check uses `sum(len((m['content'] if source is None else json.dumps(m)).encode()) + 64 for m in messages) + 64`; the post-compaction loop uses `sum(len(json.dumps(m).encode()) + 64 for m in messages) + 64`; `_window_size` is documented as the request window cost but is bypassed.
Suggested change: Extract one request-measurement helper and call it for both admission checks and booking; delete the inline content-only shortcut.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Add a context test with `source=None` and a message carrying tool_calls/metadata; assert the first booked bound equals `_window_size(request)` and equals the post-compaction formula.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_context.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`_completion` measures request size with two different formulas and bypasses the documented `_window_size` seam, so the ledger can book a bound that does not match the compaction threshold.
Finding key: gateway-window-accounting-drift
