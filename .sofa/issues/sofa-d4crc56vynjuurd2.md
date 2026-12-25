---
schema: 1
id: sofa-d4crc56vynjuurd2
title: Use unique temp files and consistent 0600 permissions in atomic writes
type: chore
created: '2026-12-23T00:02:51Z'
author: sofa
source: null
external_ref: sofa:quality-review:404cdc6bc07a8bc3912a5be01d1fe6bd
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component gateway · class level
Location: src/sofa/provider_budget.py:remember
Observed: Fixed temp path can be written by two processes at once; permissions are applied after the file becomes visible (and missing on two writers); no fsync.
Expected: One atomic-write helper with a unique `mkstemp` temp in the target directory, mode 0600 before writing secret data, fsync, `os.replace`, and consistent use across gateway_admin/provider_budget.
Evidence: `remember` uses `temp = path.with_name(path.name + '.new')` then `temp.write_text(...)` and `os.replace(temp, path)`. Smell observations record write_config/save_binding using `.name.new`, only save_binding applying `chmod(0o600)` after replace, and no shared writer.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Run two concurrent `provider_budget.remember`/`save_binding` calls and assert both resulting files are valid JSON/YAML; add a test checking the temp file mode before replace and the final binding mode; static check no fixed `.new` temp.
Affected paths: src/sofa/provider_budget.py, src/sofa/gateway_admin.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The config/budget writers implement atomic replace independently with fixed sibling temp names and different permission hardening. Concurrent writers collide on the same temp path, corrupting JSON/YAML, and secret-bearing binding writes chmod after os.replace rather than creating the temp with 0600, leaving a readable window. Factor one writer that creates a unique temp, sets permissions, fsyncs, and replaces.
Finding key: gateway-atomic-write-temp-race
