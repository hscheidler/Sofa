---
schema: 1
id: sofa-sfwjctutw4na4sku
title: Use _window_size consistently for booking and compaction thresholds
type: chore
created: '2026-12-22T23:26:39Z'
author: sofa
source: null
external_ref: sofa:quality-review:0c778ba0537d881357128628749605f1
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component gateway · component level
Location: src/sofa/gateway.py:_completion:while True
Observed: Admission/compaction and ledger booking can use different accounting for the same message list.
Expected: One token/window accounting function used by admission, compaction, and booking.
Evidence: First check: sum(len((m['content'] if source is None else json.dumps(m)).encode()) + 64 for m in messages) + 64; post-compaction loop: sum(len(json.dumps(m).encode()) + 64 for m in messages) + 64. _window_size is not called at either site.
Suggested change: Replace both inline formulas with _window_size(messages, output, source=...); add a focused unit test for the source=None and source-set cases.
Impact: high · Effort: s · Confidence: high
Check/sensor: Run python -m unittest tests.sofa.test_gateway_context.GatewayContextContractTests.test_over_threshold_research_is_compacted_before_the_request tests.sofa.test_gateway_context.GatewayContextContractTests.test_begin_request_books_the_token_estimate_not_raw_bytes; add a test asserting both checks call the same helper.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_window_size is documented as the request window cost, but _completion bypasses it with two inline formulas that differ: the first check uses content-only bytes when source is None, while the post-compaction loop always JSON-dumps messages. The same request can be measured differently before and after compaction.
Finding key: window-size-accounting
