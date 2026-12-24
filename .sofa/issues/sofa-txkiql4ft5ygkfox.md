---
schema: 1
id: sofa-txkiql4ft5ygkfox
title: Give the catalog one canonical upstream access rather than three writable views
type: chore
created: '2026-12-22T23:34:35Z'
author: sofa
source: null
external_ref: sofa:quality-review:9202b219c6a0f51c2eb8ff1eca465811
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component gateway · component level
Location: src/sofa/gateway_admin.py:installed_catalog/build_config
Observed: There is no single consumer-facing way to read a row's upstream. The loader and renderer expose different row shapes, and comments say parity checkers read whichever view they were written against.
Expected: Catalog loading exposes a canonical row/accessor for upstream; rendering emits only LiteLLM keys. Consumers should not need to probe row, litellm_params, and model_info for the same join value.
Evidence: installed_catalog performs `info.setdefault("upstream", upstream)`, `params.setdefault("upstream", upstream)`, and `row.setdefault("upstream", upstream)`; build_config pops `upstream` from params, row, and model_info. tests/sofa/test_gateway_admin.py:test_catalog_rows_carry_the_upstream_join_key_and_config_drops_it and :test_catalog_upstream_join_values_match_the_route_suffix pin all three views.
Suggested change: Represent catalog rows with a typed/normalized upstream accessor and make build_config derive LiteLLM rows from that accessor rather than stripping three duplicated keys.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Run `python -m unittest tests.sofa.test_gateway_admin` plus the concurrency parity tests after centralizing the accessor; add a test that a parity checker reads one documented accessor and still joins all rows.
Affected paths: src/sofa/gateway_admin.py, tests/sofa/test_gateway_admin.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

installed_catalog injects the `upstream` join key into the row, litellm_params, and model_info, and build_config removes it from all three. Consumers must know which view the current parity checker or renderer reads, and the same catalog record has different shapes depending on which accessor is used.
Finding key: gateway-catalog-upstream-canonical
