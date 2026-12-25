---
schema: 1
id: sofa-eexk225sksiqckm7
title: Provider budget cache uses a fixed temp path and no fsync/lock
type: chore
created: '2026-12-22T23:29:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:73003a1c831af3861657f545714f0e87
links:
- type: duplicates
  target: sofa-d4crc56vynjuurd2
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component gateway · class level
Location: src/sofa/provider_budget.py:remember
Observed: The durable budget cache is written through a single fixed temporary name with no durability barrier; concurrent updates can interfere and a crash may leave a stale or missing cache. Readers do not validate the cached schema.
Expected: Atomic, crash-safe, single-writer-safe persistence: unique temp file in the same directory, write + fsync file, os.replace, fsync directory, and a version/schema check on read that rejects incompatible data.
Evidence: `remember()` does `temp = path.with_name(path.name + ".new")`, `temp.write_text(...)`, `os.replace(temp, path)`. There is no `fsync`, no unique temp file, no lock. `cached()` only catches `OSError`/`ValueError` and returns `data if isinstance(data, dict) else None`, so a structurally invalid but parseable JSON object passes as a budget.
Suggested change: Extract a shared atomic-write helper that uses tempfile in the target directory, restrictive mode, fsync on file and directory, and os.replace; add a version/schema guard to `cached()`.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Add a test that runs two writers calling `remember()` with different budgets and asserts the final file parses to exactly one complete budget; add a crash-path test that leaves a truncated `.new` file and asserts `cached()` returns `None` or the last good value. Static check: `grep -n 'path.name + ".new"\|os.replace\|fsync' src/sofa/provider_budget.py`.
Affected paths: src/sofa/provider_budget.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The controller, status and report all read/write `provider-budget.json`. `remember()` writes a fixed sibling temp file and replaces it without fsync, unique temp naming, or inter-process locking. Concurrent writers can truncate each other's temp file, and a crash after replace can lose the new content; `cached()` accepts any JSON object as a valid budget.
Finding key: provider-budget-cache-atomic-write
