---
schema: 1
id: sofa-f50daf7f44a0d5982987ea4bd5acde0a
title: Provider budget module has no direct tests in component suite
type: task
created: '2026-12-23T16:13:22Z'
author: sofa
source: null
external_ref: sofa:task:sofa-f50daf7f44a0d5982987ea4bd5acde0a
links:
- type: parent-child
  target: sofa-kzksekcfe5jggcd5
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component gateway · component level
Location: src/sofa/provider_budget.py:remaining, interval, cached, remember, credential, from_gateway
Observed: Budget pacing and persistence behavior has no direct regression evidence in the scoped test suite; an incorrect threshold or cache key would not be caught by existing tests.
Expected: Add focused tests for `remaining()` with effective_budget/budgets/limit_remaining shapes, `interval()` cadence boundaries, `cached()/remember()` round-trip and corrupt cache, and `from_gateway()` missing env_file refusal.
Evidence: The component test files in scope (`test_gateway_admin.py`, `test_gateway_context.py`, `test_gateway_contract_text_guard.py`, `test_gateway_deepseek_headroom.py`, `test_gateway_local_json.py`, `test_gateway_optimizer.py`, `test_gateway_price_headroom.py`) do not import or exercise `provider_budget`; no scoped test covers `interval()` threshold branches (`>86400`, `>3600`), `remaining()` fallback keys, or `remember()/cached()` round-trip.
Suggested change: Create a test module with stub HTTP responses and a temp repo for `cache_path`, covering parsing, interval thresholds, atomic remember, corrupt cache handling, and credential/from_gateway refusal paths.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add or run tests under `tests/sofa/test_provider_budget.py` (or equivalent) that assert the above cases; `rg -n "provider_budget" tests/sofa` currently shows no scoped coverage.
Affected paths: src/sofa/provider_budget.py, tests/sofa
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`provider_budget.py` implements budget parsing, depletion-rate polling cadence, cache persistence and credential lookup. The supplied gateway test inventory has no test module or assertions for these functions, so failure and edge behavior is unverified.
Finding key: gateway-provider-budget-no-tests

Pinned intake evidence: {"expected":"Add focused tests for `remaining()` with effective_budget/budgets/limit_remaining shapes, `interval()` cadence boundaries, `cached()/remember()` round-trip and corrupt cache, and `from_gateway()` missing env_file refusal.","location":"src/sofa/provider_budget.py:remaining, interval, cached, remember, credential, from_gateway","observed":"Budget pacing and persistence behavior has no direct regression evidence in the scoped test suite; an incorrect threshold or cache key would not be caught by existing tests.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"`provider_budget.py` implements budget parsing, depletion-rate polling cadence, cache persistence and credential lookup. The supplied gateway test inventory has no test module or assertions for these functions, so failure and edge behavior is unverified.","sensor":"Add or run tests under `tests/sofa/test_provider_budget.py` (or equivalent) that assert the above cases; `rg -n \"provider_budget\" tests/sofa` currently shows no scoped coverage."}
