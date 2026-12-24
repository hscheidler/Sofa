---
schema: 1
id: sofa-fwv7og3fcmuuny77
title: Request window cost is recomputed by re-serializing every message on every
  research round, and again per compaction step
type: chore
created: '2026-12-22T23:53:01Z'
author: sofa
source: null
external_ref: sofa:quality-review:972922098520bd30391823b4caafdf8e
links:
- type: duplicates
  target: sofa-sfwjctutw4na4sku
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component gateway · function level
Location: src/sofa/gateway.py:_completion
Observed: Each round re-encodes every message to JSON to compute the bound, and each compaction pass re-encodes the whole conversation again after dropping a single blurb line; two divergent formulas are used instead of _window_size.
Expected: Per-message serialized byte sizes are computed once per message (cached by message identity) with a running total maintained as turns are appended and as compaction removes them, via a single estimator used by both sites, so per-round accounting is O(appended bytes) and a full compaction is O(conversation + dropped bytes).
Evidence: Inline window formulas in _completion: `sum(len((m['content'] if source is None else json.dumps(m)).encode()) + 64 for m in messages) + 64` and `sum(len(json.dumps(m).encode()) + 64 for m in messages) + 64`; smell observation 'Outer while True contains nested timing ifs, a context-threshold if with an inner while True that branches on _drop_oldest_blurb_line and _shrink_latest_round'; tests/sofa/test_gateway_context.py docstring: 'the caller's messages including the work item stay byte-identical in every request'; payload sizes 'x' * 6000 and 'x' * 20000 in the same test module.
Suggested change: Introduce one estimator (e.g. `_messages_bytes(messages)` or extend _window_size) that caches `len(json.dumps(m).encode())` per message object/id and returns the running total; maintain a total that is incremented as assistant/tool turns are appended and decremented as compaction removes bytes, and call that same function from both the pre-request guard and the compaction loop instead of the two inline sums.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Profile `python -m cProfile -s cumtime -m unittest tests.sofa.test_gateway_context.GatewayContextContractTests.test_over_threshold_research_is_compacted_before_the_request` and grep for json.dumps/encode frames above the inference call; keep tests.sofa.test_gateway_context green (bound equality assertions in test_over_threshold_research_is_compacted_before_the_request and test_compaction_stops_at_the_window_threshold must still hold).
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_context.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The per-round size accounting in _completion serializes the whole conversation to measure it. The caller's own messages are byte-identical across every request in a run (that invariant is documented and guarded by tests/sofa/test_gateway_context.py), and the earlier assistant/tool turns only grow by append, so the invariant per-message byte sizes are being recomputed from scratch each round. Inside the compaction branch the same sum is evaluated inside a while loop that drops one blurb line per pass, which makes compaction quadratic in the number of dropped lines. Two different inline formulas are used (one content-only shortcut when source is None, one full json.dumps of each message), both bypassing _window_size, so a future fix to the estimator would not reach either call site. Cost scales with research rounds x total payload (the tests already exercise 'x' * 6000 and 'x' * 20000 payloads), and the JSON encoding work is pure Python CPU on the critical path before each inference call.
Finding key: gateway-window-cost-reserialization
