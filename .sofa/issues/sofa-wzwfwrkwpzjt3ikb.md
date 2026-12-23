---
schema: 1
id: sofa-wzwfwrkwpzjt3ikb
title: Use one concurrency-safe atomic-write helper for config, binding, and budget
  cache
type: chore
created: '2026-12-22T23:26:08Z'
author: sofa
source: null
external_ref: sofa:quality-review:ec91e194af89429e1d3aa2d517143b96
links:
- type: duplicates
  target: sofa-d4crc56vynjuurd2
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component gateway · component level
Location: src/sofa/provider_budget.py:remember
Observed: Concurrent writers can collide on the same temp file; permissions are inconsistent; one recipe can drift from another.
Expected: One atomic_write(path, data, mode) helper using a unique temp file in the same directory, permissions set before replace, cleanup on failure.
Evidence: remember: path.parent.mkdir(mode=0o700, parents=True, exist_ok=True); temp = path.with_name(path.name + ".new"); temp.write_text(...); os.replace(temp, path). write_config and save_binding use path.with_name("." + path.name + ".new"); save_binding additionally chmods 0600 after replace. The shared recipe already differs in temp convention and permission hardening.
Suggested change: Create an atomic_write helper; route write_config, save_binding, and remember through it; use tempfile.mkstemp and os.replace, chmod before replace, unlink temp on exception.
Impact: high · Effort: m · Confidence: high
Check/sensor: Add a test that launches two threads/processes writing the same path 100 times and asserts no exceptions and valid final JSON; assert mode 0600 for binding/cache. Run python -m unittest tests.sofa.test_gateway_admin tests.sofa.test_gateway_optimizer plus the new concurrency test.
Affected paths: src/sofa/provider_budget.py, src/sofa/gateway_admin.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Three writers implement atomic replace independently and disagree on temp naming and permissions. Fixed temp names make concurrent writers race on the same path; only save_binding chmods 0600 after replace, and a crash between replace and chmod leaves the binding with default mode.
Finding key: atomic-write-helper
