---
schema: 1
id: sofa-sratxb3h6zzotvgg
title: Make price-floor guard test fail when price_floors is absent or deepseek floor
  missing
type: chore
created: '2026-12-22T23:39:22Z'
author: sofa
source: null
external_ref: sofa:quality-review:17fe6933000d7bb4c6bbaf4c7756860e
links:
- type: duplicates
  target: sofa-rpaesgvkkh7jytgc
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component gateway · component level
Location: tests/sofa/test_gateway_admin.py:ConfigTests.test_price_floors_do_not_reach_build_config_and_stay_at_or_below_the_rates
Observed: Missing `price_floors` or a missing deepseek floor causes the relevant assertions to be skipped, producing a pass with no coverage of the floor-vs-rate invariant.
Expected: The guard should fail or explicitly skip with a visible reason when required floor declarations are absent. The deepseek pin should be unconditional when the floor map is present, and the floor-vs-rate loop should always execute against the shipped catalog.
Evidence: `floors = gw.installed_catalog().get('price_floors'); if floors is None: return` and `deepseek_floor = floors.get('deepseek/deepseek-v4.1-flash-1017'); if deepseek_floor is not None: self.assertEqual(...)`. The test body can therefore return before running either the pinned-floor or floor-vs-rate assertions.
Suggested change: Replace the early return with `self.assertIsNotNone(floors, ...)`; assert the deepseek floor unconditionally once floors exist; keep a separate test for the no-floor catalog shape if absence is legitimate rather than letting the invariant test return early.
Impact: high · Effort: s · Confidence: high
Check/sensor: Temporarily remove `price_floors` or the deepseek entry from the installed `config/gateway/strata.yaml` and run `python -m unittest tests.sofa.test_gateway_admin.ConfigTests.test_price_floors_do_not_reach_build_config_and_stay_at_or_below_the_rates`; it currently stays green. After the change it should fail with a clear assertion.
Affected paths: tests/sofa/test_gateway_admin.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The test can pass without exercising its named invariant because it returns early if installed_catalog() has no price_floors and only checks the deepseek floor when present. Deleting or omitting those fields leaves the guard green, so a catalog that drops or reprices floors is not caught.
Finding key: gateway-price-floor-early-return
