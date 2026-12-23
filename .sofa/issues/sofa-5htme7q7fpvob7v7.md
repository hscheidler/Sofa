---
schema: 1
id: sofa-5htme7q7fpvob7v7
title: Make price-floor tests fail when the catalog omits the floor map or the deepseek
  entry
type: chore
created: '2026-12-22T23:22:28Z'
author: sofa
source: null
external_ref: sofa:quality-review:dcf0e3af2368b04666b1587b4f57b7a9
links:
- type: duplicates
  target: sofa-sratxb3h6zzotvgg
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component gateway · component level
Location: tests/sofa/test_gateway_admin.py:test_price_floors_do_not_reach_build_config_and_stay_at_or_below_the_rates; tests/sofa/test_gateway_price_headroom.py:PriceFloorsMapGuardTest.test_price_floors_map_stays_declared_and_the_glm_floor_stays_at_or_below_the_declared_rate
Observed: The tests can pass without exercising the declared floor map or the deepseek floor relation named in their titles/docstrings.
Expected: Missing required floor data fails the guard; if data is legitimately optional, use explicit skipTest with a reason rather than a silent early return.
Evidence: test_gateway_admin.py does `floors = gw.installed_catalog().get('price_floors'); if floors is None: return` and then guards `if deepseek_floor is not None:`. test_gateway_price_headroom.py does `restored = floors.get(...); if restored is not None: self.assertEqual(restored, ...)`.
Suggested change: Assert the floor map and deepseek entry are present, or convert optional branches to skipTest with an explicit reason; add a test that mocks installed_catalog without price_floors and expects failure.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Run those tests with a mocked installed_catalog returning no price_floors; currently green, after fix should fail. Use python -m unittest discover -s tests/sofa -p 'test_gateway_*headroom*.py' and -p 'test_gateway_admin.py'.
Affected paths: tests/sofa/test_gateway_admin.py, tests/sofa/test_gateway_price_headroom.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Price-floor guard tests early-return or wrap assertions in `if ... is not None`, so they pass vacuously when the shipped catalog omits the exact data they claim to protect. The tests can report green while never checking the floor map or the deepseek floor value.
Finding key: gateway-price-floor-tests-vacuous
