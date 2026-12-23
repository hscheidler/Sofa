---
schema: 1
id: sofa-nocwe7xr65ottj3l
title: Split gateway_admin into catalog/config, binding/state, and process/probe modules
type: chore
created: '2026-12-22T23:20:30Z'
author: sofa
source: null
external_ref: sofa:quality-review:f7e05f94c07aea9d32bbaaf4f91c3853
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component gateway · component level
Location: src/sofa/gateway_admin.py:module
Observed: A change to the catalog join contract, binding format, or process lifecycle all land in gateway_admin; the same join key is created in three views and removed in three views.
Expected: Separate modules for catalog/config rendering, binding/env persistence, and process/probe lifecycle, each with one change driver and no knowledge of the other's internal row shapes.
Evidence: The module combines installed_catalog/upstream_of/route_string/named_routes/with_upstream/build_config/config_text/write_config, read_env_file/load_binding/save_binding, up/down/resolve_litellm, and probe/status. installed_catalog sets 'upstream' on row, litellm_params, and model_info; build_config pops it from params, row, and model_info. down uses os.kill(pid, 15), and probe/up embed timing defaults.
Suggested change: Extract gateway_catalog/gateway_config, gateway_binding, and gateway_process modules; resolve the upstream join key once at the parity boundary instead of setting and popping it across three views.
Impact: high · Effort: m · Confidence: high
Check/sensor: Existing python -m unittest discover -s tests/sofa -p 'test_gateway_admin.py'; add import-boundary tests that catalog rendering does not import subprocess and process lifecycle does not import build_config.
Affected paths: src/sofa/gateway_admin.py, tests/sofa/test_gateway_admin.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

gateway_admin renders LiteLLM config, persists secrets/bindings, spawns and kills processes, and probes HTTP from one module. Catalog schema changes, config rendering changes, binding format changes, and process lifecycle changes all edit the same file. The upstream join key is synthesized in three row views and then stripped in the renderer, showing the coupling concretely.
Finding key: gateway-admin-module-split
