---
schema: 1
id: sofa-xjgmjx5rnm63b577
title: Two guarded test modules document contradictory deepseek price rules and stale
  example figures
type: chore
created: '2026-12-22T23:36:49Z'
author: sofa
source: null
external_ref: sofa:quality-review:dfabe1c87b9206da42ee67207e441a58
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component gateway · component level
Location: tests/sofa/test_gateway_deepseek_headroom.py:module docstring (and test_max_price_strictly_above_declared_rate docstring)
Observed: One docstring denies a confirmed list price exists and documents 0.05/0.30; other documents in the same component record a confirmed 0.036/0.50 and pin it. The method named `test_max_price_strictly_above_declared_rate` also documents (and asserts) equality, so the name and the doc disagree with the title of the check it performs.
Expected: One authoritative statement of the deepseek price rule and the confirmed figures, cross-referenced from every guard; example numbers in docstrings match the pinned catalog values; the method name states the relation it actually asserts.
Evidence: deepseek module docstring: "the declared rate x1e6 equals the routing cap on both sides (5.0e-8 -> 0.05, 3.0e-7 -> 0.30)" and "The list price was NOT re-derived: no operator-confirmed OpenRouter figure exists for this route, so a strict `cap > rate` assertion would pin an unverified number... the missing list price is routed from intake as its own defect". tests/sofa/test_gateway_price_headroom.py module docstring: "the deepseek route's rate and cap are re-derived above the operator-confirmed list price ($0.036/$0.50 per M, decision sofa-ylcpqdhbe7q5nfr2)"; tests/sofa/test_gateway_admin.py pins the deepseek floor at {"prompt": 0.036, "completion": 0.50}.
Suggested change: Rewrite the deepseek docstring from the confirmed decision sofa-ylcpqdhbe7q5nfr2: state that rate x1e6 == cap on both sides at $0.036/$0.50, drop the stale 5.0e-8/3.0e-7 -> 0.05/0.30 example, delete the 'no confirmed figure exists' paragraph (or re-state it as history), and rename the equality assertion (e.g. test_declared_rate_equals_routing_cap) or keep the old name only if a strict-above check is reintroduced.
Impact: medium · Effort: s · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_gateway_deepseek_headroom tests.sofa.test_gateway_price_headroom tests.sofa.test_gateway_admin` plus `grep -rn '0.05\|0.30\|0.036\|0.50\|sofa-ylcpqdhbe7q5nfr2' tests/sofa/test_gateway_deepseek_headroom.py tests/sofa/test_gateway_price_headroom.py tests/sofa/test_gateway_admin.py`.
Affected paths: tests/sofa/test_gateway_deepseek_headroom.py, tests/sofa/test_gateway_price_headroom.py, tests/sofa/test_gateway_admin.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The deepseek headroom sensor tells maintainers the list price was never re-derived and shows cap figures 0.05/0.30 as the applied rule, while the sibling price-headroom guard documents an operator-confirmed $0.036/$0.50 list price (decision sofa-ylcpqdhbe7q5nfr2) and asserts floors/caps against it. A maintainer cannot tell which document is authoritative, and the numeric example in the deepseek docstring no longer describes the applied rule.
Finding key: deepseek-price-docs-contradict
