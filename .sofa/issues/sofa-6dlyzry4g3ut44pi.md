---
schema: 1
id: sofa-6dlyzry4g3ut44pi
title: Replace silently-returning guards with explicit failures in price-floor/headroom
  tests
type: chore
created: '2026-12-22T23:44:41Z'
author: sofa
source: null
external_ref: sofa:quality-review:ec872b7851368b7894cdca90381b91c3
links:
- type: duplicates
  target: sofa-rpaesgvkkh7jytgc
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component gateway · file level
Location: tests/sofa/test_gateway_admin.py:ConfigTests.test_price_floors_do_not_reach_build_config_and_stay_at_or_below_the_rates; tests/sofa/test_gateway_price_headroom.py:PriceFloorsMapGuardTest.test_price_floors_map_stays_declared_and_the_glm_floor_stays_at_or_below_the_declared_rate
Observed: A missing price_floors map or missing deepseek entry makes the guard pass green with zero assertions executed, so the guard cannot catch the deletion it documents.
Expected: The test either supplies a fixture containing the floors (and asserts the invariant on it) or fails/skips visibly when the shipped catalog lacks the key, so a green result means the invariant was checked.
Evidence: Recorded observation: `floors = gw.installed_catalog().get('price_floors'); if floors is None: return` and the deepseek assertion wrapped in `if deepseek_floor is not None:`; 'The test can pass without exercising the invariant named in its title when the catalog omits either value'; in test_gateway_price_headroom 'when the entry is absent the assertion is skipped entirely and the guard passes green on a missing/re-pinned floor — the very condition the docstring says it must catch.'
Suggested change: Inject a fixture catalog with price_floors via mock.patch.object(gw, 'installed_catalog', ...) (as other tests already do) and assert the floor relation on it; if the shipped catalog is genuinely optional, call self.skipTest('catalog declares no price_floors') instead of bare return and fail if the named deepseek entry is absent.
Impact: medium · Effort: s · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_gateway_admin.ConfigTests.test_price_floors_do_not_reach_build_config_and_stay_at_or_below_the_rates tests.sofa.test_gateway_price_headroom` after temporarily deleting price_floors from a fixture: the test must fail (or skip visibly), not pass with no assertions.
Affected paths: tests/sofa/test_gateway_admin.py, tests/sofa/test_gateway_price_headroom.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Several gateway test guards early-return or skip assertions when the catalog omits a value, so the test reports pass while never exercising the invariant named in its title. Examples: test_gateway_admin ConfigTests.test_price_floors_do_not_reach_build_config_and_stay_at_or_below_the_rates does `floors = gw.installed_catalog().get('price_floors'); if floors is None: return`, and wraps the deepseek floor pin in `if deepseek_floor is not None:`; test_gateway_price_headroom does the same for the deepseek floor. If these guards are allowed to pass vacuously, the only thing that can no longer be detected is the defect they exist for (a deleted/re-pinned floor). Either make the catalog fixture explicit (construct floors in the test or fail when absent) or convert the vacuous path into self.skipTest with a message so the pass is visible.
Finding key: price-floor-vacuous-guards
