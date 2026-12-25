---
schema: 1
id: sofa-2ljkcs5i4n7boixi
title: Deepseek floor guard must not skip when entry is absent
type: chore
created: '2026-12-22T23:39:50Z'
author: sofa
source: null
external_ref: sofa:quality-review:5fec55aebb9f5d53272815b57a6c8184
links:
- type: duplicates
  target: sofa-rpaesgvkkh7jytgc
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component gateway · component level
Location: tests/sofa/test_gateway_price_headroom.py:PriceFloorsMapGuardTest.test_price_floors_map_stays_declared_and_the_glm_floor_stays_at_or_below_the_declared_rate
Observed: A missing deepseek floor is treated as success, so the guard cannot distinguish documented absence from accidental deletion or an omitted fixture.
Expected: The test should encode the intended allowed states explicitly: either assert the entry is present with the confirmed value, or assert absence only when the catalog contract says absence is the expected state. It should not silently skip.
Evidence: `restored = floors.get("deepseek/deepseek-v4.1-flash-1017"); if restored is not None: self.assertEqual(restored, {"prompt": 0.036, "completion": 0.50}, ...)`. When `restored` is None the assertion is skipped entirely.
Suggested change: Remove the `if restored is not None` guard and make the test assert the exact allowed contract (present+value or documented absence). Split the allowed-absence case into its own named test if needed.
Impact: high · Effort: s · Confidence: high
Check/sensor: Delete the deepseek entry from `price_floors` and run `python -m unittest tests.sofa.test_gateway_price_headroom.PriceFloorsMapGuardTest`; currently green. After the fix it should either fail or assert the documented absence branch explicitly.
Affected paths: tests/sofa/test_gateway_price_headroom.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

In PriceFloorsMapGuardTest, the deepseek floor assertion is guarded by `if restored is not None`. If the deepseek entry is deleted from price_floors, the test still passes even though the docstring says the entry must be either removed or re-pinned, and the guard is meant to catch a missing entry.
Finding key: gateway-deepseek-floor-conditional-skip
