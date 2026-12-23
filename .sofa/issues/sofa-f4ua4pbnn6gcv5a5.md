---
schema: 1
id: sofa-f4ua4pbnn6gcv5a5
title: Price-headroom tests mutate module global without mock isolation
type: chore
created: '2026-12-22T23:40:50Z'
author: sofa
source: null
external_ref: sofa:quality-review:59363604a01122e460adba90d83a9ec2
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component gateway · component level
Location: tests/sofa/test_gateway_price_headroom.py:LedgerRateSourceTest.test_openrouter_rates_read_both_declared_cost_fields and CatalogBoundaryGuardTest.test_zero_price_classifier_rule_stays_intact
Observed: Shared module state is mutated by direct assignment, so concurrent or interleaved tests can observe the fake rows; a parallel runner can leave the module in a modified state.
Expected: Use `mock.patch.object(project_config, "gateway_rows", ...)` or a helper context manager so restoration is guaranteed by the test framework and the mutation is scoped to the test.
Evidence: `original = project_config.gateway_rows; project_config.gateway_rows = lambda: [row, local]` with restoration in `finally`. Other tests in the component use `mock.patch.object`, e.g. `test_gateway_local_json.py` patches `gateway.build_opener`.
Suggested change: Replace manual save/restore of `project_config.gateway_rows` with `mock.patch.object(project_config, "gateway_rows", new=...)` or a small context-manager helper in both tests.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Run the price-headroom tests with a parallel/random-order runner or insert a test that reads `project_config.gateway_rows` between the assignment and finally; direct assignment is observable. Replacing with `patch.object` removes the shared write.
Affected paths: tests/sofa/test_gateway_price_headroom.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Two tests assign and restore `project_config.gateway_rows` directly instead of using `mock.patch.object`. If tests are run in parallel or an interleaved test observes the module, the mutated global leaks; the finally block only protects sequential failures.
Finding key: gateway-global-gateway-rows-monkeypatch
