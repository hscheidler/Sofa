---
schema: 1
id: sofa-4cvlopi7kjmj3tac
title: Make price-floor guards fail when the declared floors are absent
type: chore
created: '2026-12-22T23:12:38Z'
author: sofa
source: null
external_ref: sofa:quality-review:03eefa9c882dd892ca933ce65bfa8dca
links:
- type: duplicates
  target: sofa-5htme7q7fpvob7v7
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component gateway · component level
Location: tests/sofa/test_gateway_admin.py:ConfigTests.test_price_floors_do_not_reach_build_config_and_stay_at_or_below_the_rates; tests/sofa/test_gateway_price_headroom.py:PriceFloorsMapGuardTest
Observed: Deleting the `price_floors` map or omitting the deepseek entry makes these tests pass green instead of failing the floor-presence and pinning contract.
Expected: Required floor entries are asserted present, with a clear failure when absent; conditional checks only cover genuinely optional data and are visibly reported.
Evidence: `floors = gw.installed_catalog().get('price_floors'); if floors is None: return` exits early; the deepseek pin is guarded by `if deepseek_floor is not None`; the price-headroom guard similarly wraps the restored deepseek floor in `if restored is not None`.
Suggested change: Assert the floor map and required deepseek/glm entries exist before comparing values; replace early returns with `self.fail` or `assertIsNotNone` plus row identifiers.
Impact: high · Effort: s · Confidence: high
Check/sensor: Run the two guards against a catalog fixture with no `price_floors` and no deepseek floor; both must fail with the missing-floor condition, not pass.
Affected paths: tests/sofa/test_gateway_admin.py, tests/sofa/test_gateway_price_headroom.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The price-floor tests can pass without checking the invariant named in their titles because absent floors and absent deepseek entries are silently skipped.
Finding key: gateway-price-floor-tests-skip
