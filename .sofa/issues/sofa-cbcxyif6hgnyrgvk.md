---
schema: 1
id: sofa-cbcxyif6hgnyrgvk
title: Replace predictable temp-file writes with exclusive 0600 atomic writes
type: chore
created: '2026-12-22T23:57:07Z'
author: sofa
source: null
external_ref: sofa:quality-review:f9e98181673b40e7534bb5e7155ab1d1
links:
- type: duplicates
  target: sofa-d4crc56vynjuurd2
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component gateway · function level
Location: src/sofa/provider_budget.py:remember
Observed: Predictable temp path in a possibly shared directory, symlink-following write_text, no O_EXCL, no consistent 0600 mode, and directory mode not revalidated when already present.
Expected: Create the temp file with mkstemp/O_CREAT|O_EXCL in the target directory, mode 0600, write and fsync, then os.replace; ensure the state directory is 0700 and reject symlinked targets.
Evidence: provider_budget.remember does `temp = path.with_name(path.name + ".new"); temp.write_text(json.dumps(...) + "\n", encoding="utf-8"); os.replace(temp, path)`. Recorded smell evidence shows gateway_admin.write_config/save_binding use the same fixed pattern, only save_binding chmods 0o600, and gateway_home may be shared across containers.
Suggested change: Factor one safe_atomic_write(path, data, mode=0o600) helper using tempfile.mkstemp(dir=path.parent), os.fchmod, write/fsync, and os.replace, and use it from remember, write_config, and save_binding after validating the state directory ownership/mode.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Add tests that pre-create the predictable temp path as a symlink to a victim file, call remember/write_config, and assert the victim file is unchanged; assert final file mode is 0600 and temp names are not fixed.
Affected paths: src/sofa/provider_budget.py, src/sofa/gateway_admin.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The atomic-write helpers use a fixed sibling temp filename and Path.write_text before os.replace. write_text follows symlinks, and the parent directory mode is only applied when the directory is newly created. gateway_admin explicitly documents a host-shared gateway home for multiple containers. An attacker able to write that directory can pre-create a symlink so the write truncates an arbitrary target or races concurrent writers. Permission hardening is also inconsistent across writers.
Finding key: gateway-predictable-temp-symlink-write
