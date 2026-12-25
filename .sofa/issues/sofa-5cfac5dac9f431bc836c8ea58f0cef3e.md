---
schema: 1
id: sofa-5cfac5dac9f431bc836c8ea58f0cef3e
title: Price-floor tests pass vacuously when catalog data is absent
type: task
created: '2026-12-23T16:42:47Z'
author: sofa
source: null
external_ref: sofa:task:sofa-5cfac5dac9f431bc836c8ea58f0cef3e
links:
- type: parent-child
  target: sofa-rpaesgvkkh7jytgc
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component gateway · function level
Location: tests/sofa/test_gateway_admin.py:ConfigTests.test_price_floors_do_not_reach_build_config_and_stay_at_or_below_the_rates
Observed: A catalog missing price_floors or the deepseek floor makes both tests pass with zero assertions on the floors, even though their docstrings state the deepseek entry must be 'either removed or re-pinned ... never the stale 0.045/0.25'.
Expected: Missing required catalog data either fails the test or skips it visibly (self.skipTest with a reason); a guard never reports success while skipping the invariant it documents.
Evidence: `floors = gw.installed_catalog().get("price_floors"); if floors is None: return`; `deepseek_floor = floors.get("deepseek/deepseek-v4.1-flash-1017"); if deepseek_floor is not None: self.assertEqual(...)`; and in tests/sofa/test_gateway_price_headroom.py `restored = floors.get("deepseek/deepseek-v4.1-flash-1017"); if restored is not None: self.assertEqual(...)`.
Suggested change: Replace early `return` and `if ... is not None` with self.fail/assertIsNotNone (or self.skipTest when an entry is intentionally absent, with an explicit reason); assert the presence of the maps before iterating them.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Delete `price_floors` from config/gateway/strata.yaml and run `python -m unittest tests.sofa.test_gateway_admin.ConfigTests.test_price_floors_do_not_reach_build_config_and_stay_at_or_below_the_rates`; it passes today and must fail (or visibly skip) after the fix.
Affected paths: tests/sofa/test_gateway_admin.py, tests/sofa/test_gateway_price_headroom.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The price-floor invariant tests can pass green without exercising the invariant named in their titles. test_price_floors_do_not_reach_build_config_and_stay_at_or_below_the_rates returns early when the catalog declares no price_floors, and guards the deepseek pin behind `if deepseek_floor is not None`; test_gateway_price_headroom.py similarly wraps the deepseek floor check in `if restored is not None`. Deleting the map or the deepseek entry therefore silences the guard instead of failing, so the error path (missing/mis-pinned floor data) is exactly what the suite cannot detect.
Finding key: price-floor-vacuous-guard

Pinned intake evidence: {"expected":"Missing required catalog data either fails the test or skips it visibly (self.skipTest with a reason); a guard never reports success while skipping the invariant it documents.","location":"tests/sofa/test_gateway_admin.py:ConfigTests.test_price_floors_do_not_reach_build_config_and_stay_at_or_below_the_rates","observed":"A catalog missing price_floors or the deepseek floor makes both tests pass with zero assertions on the floors, even though their docstrings state the deepseek entry must be 'either removed or re-pinned ... never the stale 0.045/0.25'.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"The price-floor invariant tests can pass green without exercising the invariant named in their titles. test_price_floors_do_not_reach_build_config_and_stay_at_or_below_the_rates returns early when the catalog declares no price_floors, and guards the deepseek pin behind `if deepseek_floor is not None`; test_gateway_price_headroom.py similarly wraps the deepseek floor check in `if restored is not None`. Deleting the map or the deepseek entry therefore silences the guard instead of failing, so the error path (missing/mis-pinned floor data) is exactly what the suite cannot detect.","sensor":"Delete `price_floors` from config/gateway/strata.yaml and run `python -m unittest tests.sofa.test_gateway_admin.ConfigTests.test_price_floors_do_not_reach_build_config_and_stay_at_or_below_the_rates`; it passes today and must fail (or visibly skip) after the fix."}
