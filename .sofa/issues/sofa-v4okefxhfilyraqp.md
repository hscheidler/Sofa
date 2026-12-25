---
schema: 1
id: sofa-v4okefxhfilyraqp
title: Three atomic-write copies disagree on temp naming and permission hardening
  and leave temp files on failure
type: chore
created: '2026-12-22T23:51:22Z'
author: sofa
source: null
external_ref: sofa:quality-review:790f792f790a3064c82d18cdf07b3423
links:
- type: duplicates
  target: sofa-d4crc56vynjuurd2
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component gateway · function level
Location: src/sofa/gateway_admin.py:write_config
Observed: Failed writes can leave `*.new` files behind; the secret-bearing binding file exists under default umask between os.replace and chmod; permission/temp behaviour differs across the three writers with no stated reason.
Expected: One shared atomic write helper with explicit file mode (created before replace), temp naming and an unlink-on-failure cleanup, used by config, binding and budget caches.
Evidence: Recorded gateway observations: write_config/save_binding use `path.with_name("." + path.name + ".new")` while provider_budget.remember uses `path.with_name(path.name + ".new")`; only save_binding applies chmod(0o600) after os.replace; all three use `mkdir(mode=0o700, parents=True, exist_ok=True)` + write_text + os.replace with no cleanup on exception. (save_binding body was not in the supplied excerpt; evidence is the recorded observation.)
Suggested change: Factor a single `atomic_write(path, text, *, mode=0o600)` that creates the temp with secure permissions, replaces, and deletes the temp on any exception; call it from write_config, save_binding and provider_budget.remember.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Inject an exception into write_text/os.replace and assert no `*.new` remains; call save_binding and check the file mode before/after replace; run `python -m unittest tests.sofa.test_gateway_admin`.
Affected paths: src/sofa/gateway_admin.py, src/sofa/provider_budget.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

write_config, save_binding and provider_budget.remember each re-implement mkdir + write temp + os.replace with diverging details: temp names differ, only save_binding applies chmod 0o600 (after os.replace, leaving a window where a secret-bearing file has default permissions), and none unlinks the temp file when write_text or os.replace fails. A fixed copy in one place does not fix the others, and a mid-write failure leaves a stray `.new` artifact next to the real file.
Finding key: atomic-write-divergence-cleanup
