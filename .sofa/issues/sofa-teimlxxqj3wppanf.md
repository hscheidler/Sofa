---
schema: 1
id: sofa-teimlxxqj3wppanf
title: Gateway binding secret is chmod'ed only after replace and atomic writers diverge
type: chore
created: '2026-12-22T23:29:21Z'
author: sofa
source: null
external_ref: sofa:quality-review:7f3f0378de3e952303d539e632b9787c
links:
- type: duplicates
  target: sofa-ewdsjxpnoiqhwpvy
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component gateway · class level
Location: src/sofa/gateway_admin.py:save_binding
Observed: A crash or concurrent reader between `os.replace` and `chmod` can expose the master-key binding with default permissions. The three persistent writers already disagree on temp naming and permission hardening.
Expected: One shared atomic-write helper that creates the temp file with restrictive mode (0o600 for the binding), writes and fsyncs it, fsyncs the directory, then replaces; no post-replace permission window.
Evidence: Recorded observation: `write_config` and `save_binding` use `path.with_name('.' + path.name + '.new')` + `write_text` + `os.replace`; only `save_binding` applies `chmod 0o600` after the replace; `provider_budget.remember` uses `path.name + '.new'` instead. No fsync appears in any of the three paths. `tests/sofa/test_gateway_admin.py:test_write_config_is_idempotent_and_refuses_drift` tests content/idempotence only, not crash or permission ordering.
Suggested change: Introduce a single durable atomic-write utility with mode, fsync and directory-fsync semantics; use it for `write_config`, `save_binding` and `provider_budget.remember`.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Add a test that monkeypatches `os.replace` to inspect the temp file mode before replacement and asserts 0o600 for the binding; add a test that raises after write and asserts no permissive binding file remains. Static check: `grep -n 'chmod\|os.replace\|\.new' src/sofa/gateway_admin.py src/sofa/provider_budget.py`.
Affected paths: src/sofa/gateway_admin.py, src/sofa/provider_budget.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The gateway binding file carries the master key and is written by `save_binding`/`write_config`, while `provider_budget.remember` implements a third atomic-write recipe. The recorded implementation applies `chmod(0o600)` only after `os.replace`, leaving a window where the secret file has the process umask; write_config does not chmod at all, and temp naming differs between writers.
Finding key: gateway-binding-atomic-write
