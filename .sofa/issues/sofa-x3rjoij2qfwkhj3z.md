---
schema: 1
id: sofa-x3rjoij2qfwkhj3z
title: Price-headroom guards depend on live installed catalog state
type: chore
created: '2026-12-22T23:41:22Z'
author: sofa
source: null
external_ref: sofa:quality-review:d2419fe0c2cc74f446a9a0ce4607c09e
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component gateway · component level
Location: tests/sofa/test_gateway_price_headroom.py:catalog_text / installed_catalog callers (VerifierRoutePriceHeadroomTest, DeepseekPriceRuleTest, CatalogBoundaryGuardTest)
Observed: Test outcomes depend on the host's installed gateway catalog rather than only on code under test; a missing or drifted installation can turn guarded assertions into failures or into absence checks that pass vacuously.
Expected: Keep a small explicit fixture for behavior tests, and have separate contract tests that assert the shipped catalog file exists and satisfies the documented invariants without treating missing data as ordinary test input.
Evidence: `catalog_text()` does `project_config.local_file(project_config.SHARED / "config" / "gateway", "strata.yaml").read_text()`, and tests call `installed_catalog()`. The docstring says the catalog is read through `installed_catalog`, so the loader is guarded, but the file is external to the test body.
Suggested change: Split fixture-based unit tests from shipped-catalog contract tests; load the catalog once through a test helper that fails loudly when absent, and pass fixture rows to tests that need specific shapes.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Run `python -m unittest tests.sofa.test_gateway_price_headroom` against an empty or missing `config/gateway/strata.yaml`; current tests fail on read or skip/vacuous checks. After fixing, fixture-based tests should be independent of install state and contract tests should fail explicitly with a clear message.
Affected paths: tests/sofa/test_gateway_price_headroom.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The price-headroom tests read the installed catalog from disk through `catalog_text()` and `installed_catalog()`. A missing, stale, or operator-modified install changes test inputs without any visible fixture, causing failures or vacuous absence checks; this is a test determinism and mystery-guest issue.
Finding key: gateway-live-installed-catalog-dependency
