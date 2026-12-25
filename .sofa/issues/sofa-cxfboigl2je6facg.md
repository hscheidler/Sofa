---
schema: 1
id: sofa-cxfboigl2je6facg
title: installed_catalog re-reads, re-parses, deep-copies and re-walks the shared
  catalog on every call
type: chore
created: '2026-12-22T23:54:26Z'
author: sofa
source: null
external_ref: sofa:quality-review:dcfa71fb21044e7ea93b2ec8f0d0b03d
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component gateway · function level
Location: src/sofa/gateway_admin.py:installed_catalog
Observed: Each installed_catalog() call performs file read + YAML parse + full deep copy + recursive tree walk + per-row setdefault pass with no caching.
Expected: The installed catalog is parsed and joined once per catalog file version and reused for the process lifetime (invalidated on file mtime/content change), and the join-key derivation touches only route-bearing mappings without deep-copying the entire registry.
Evidence: `catalog = with_upstream(load_yaml(local_file(SHARED/"config"/"gateway", "strata.yaml").read_text()))` followed by a second loop over `catalog.get("model_list", [])` re-deriving upstream per row; with_upstream deep-copies and calls named_routes, which recurses through every dict and list in the registry; tests/sofa/test_gateway_admin.py:ConfigTests.test_price_floors_do_not_reach_build_config_and_stay_at_or_below_the_rates calls gw.installed_catalog() twice in one method, and test_gateway_price_headroom.py re-reads the same file through catalog_text().
Suggested change: Memoise the parse in gateway_admin keyed by path + mtime/size (returning a fresh or read-only view so callers cannot mutate the cache), and derive `upstream` in a single pass over the route-bearing mappings found during the walk rather than combining a full deepcopy with a second model_list loop.
Impact: low · Effort: s · Confidence: medium
Check/sensor: Count calls with a test that patches `gateway_admin.load_yaml` and calls `installed_catalog()` (and `build_config({})`) repeatedly, asserting the parse runs once; keep tests/sofa/test_gateway_admin.py and tests/sofa/test_gateway_price_headroom.py green, and confirm no test relies on mid-run catalog edits being observed by a cached load (the test that mocks installed_catalog patches the function itself, so it is unaffected).
Affected paths: src/sofa/gateway_admin.py, tests/sofa/test_gateway_admin.py, tests/sofa/test_gateway_price_headroom.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

installed_catalog() reads config/gateway/strata.yaml from disk, parses the YAML, then runs with_upstream, which deep-copies the whole registry and recursively walks every dict/list via named_routes to find route-bearing mappings, and then performs a second pass over model_list setting three views of the join key. The input is a shipped, content-addressed catalog that changes only when the operator reinstalls, yet the whole pipeline runs per call. build_config and the admin/status paths depend on it, and the test module itself calls installed_catalog() several times per run against the live installed file. Production call frequency is not evidenced in this slice, so this is a plausible cost rather than a confirmed bottleneck.
Finding key: gateway-catalog-reread-per-call
