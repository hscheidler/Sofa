---
schema: 1
id: sofa-ewdsjxpnoiqhwpvy
title: Create secret-bearing binding writes with restrictive permissions before content
type: chore
created: '2026-12-22T23:59:25Z'
author: sofa
source: null
external_ref: sofa:quality-review:bc37052ae64d343a333b8a7bb1985378
links:
- type: duplicates
  target: sofa-d4crc56vynjuurd2
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component gateway · component level
Location: src/sofa/gateway_admin.py:save_binding
Observed: Secret-bearing temp and final files are created under default permissions before hardening; existing directory mode is not enforced.
Expected: The gateway home directory is 0o700 and the binding temp is created 0o600 before any secret bytes are written; replace preserves 0o600 with no readable window.
Evidence: Recorded repository evidence: save_binding repeats mkdir(mode=0o700, parents=True) + write_text + os.replace with a '.name.new' temp name plus chmod 0o600 after the replace; write_config uses the same temp naming without a chmod, and provider_budget.remember uses path.name + '.new'. The binding is a plain dict containing endpoint, env_file, and master_key.
Suggested change: Introduce one atomic_write_private(path, text) helper: create or chmod the directory to 0o700, create a unique temp with os.open mode 0o600 and O_EXCL, write/fsync, os.replace, and keep 0o600. Use it for save_binding, write_config, and provider_budget.remember.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Add a test to tests/sofa/test_gateway_admin.py that sets umask 0o022, pre-creates a 0o755 SOFA_GATEWAY_HOME, calls save_binding, and asserts the directory is 0o700 and the binding is 0o600; monkeypatch os.replace to assert the temp path is already 0o600 before replacement. Run python -m unittest tests.sofa.test_gateway_admin.
Affected paths: src/sofa/gateway_admin.py, src/sofa/provider_budget.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

gateway_admin.save_binding writes a temp binding.new, replaces the destination, and only then chmods 0o600. Its directory setup uses mkdir(mode=0o700, exist_ok=True), which does not tighten a pre-existing directory. Because the binding carries master_key, another local user can read it if $SOFA_GATEWAY_HOME was pre-created with broader permissions or during the temp-file window. Create temp files with restricted permissions before writing and enforce 0o700 on the directory.
Finding key: gateway-binding-write-permissions
