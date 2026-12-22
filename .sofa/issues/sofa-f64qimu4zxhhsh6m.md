---
schema: 1
id: sofa-f64qimu4zxhhsh6m
title: Make the gateway binding a typed object with explicit key access
type: chore
created: '2026-12-22T23:35:18Z'
author: sofa
source: null
external_ref: sofa:quality-review:405b196b87ce7732d995baef6f91a21d
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component gateway · component level
Location: src/sofa/gateway_admin.py:binding/load_binding
Observed: Consumers must know the binding's raw key names and whether a missing env_file is a KeyError or a Refused. A renamed or optional key requires coordinated edits across gateway_admin, provider_budget, and tests.
Expected: A Binding object exposes endpoint, env_file, and master_key through validated fields/methods, so missing or malformed values fail in one documented place.
Evidence: provider_budget.credential calls `gateway_admin.read_env_file(binding["env_file"])["OPENROUTER_API_KEY"]`; provider_budget.from_gateway calls `gateway_admin.load_binding()` and checks `if not binding.get("env_file")`; gateway_admin's status/down/up/auth_headers read binding keys directly. tests/sofa/test_gateway_admin.py exercises load_binding/save_binding through raw dictionaries.
Suggested change: Replace the binding dict with a dataclass (or at least a validated accessor) and route load_binding, save_binding, status/down/up, auth_headers, and provider_budget through it.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add gateway_admin binding tests for missing/renamed keys, then run `python -m unittest tests.sofa.test_gateway_admin` and any provider_budget tests.
Affected paths: src/sofa/gateway_admin.py, src/sofa/provider_budget.py, tests/sofa/test_gateway_admin.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The binding is a raw dict with endpoint, env_file, and master_key. Different consumers read it directly, and provider_budget repeats checks around the env_file key instead of using a shared accessor.
Finding key: gateway-binding-typed
