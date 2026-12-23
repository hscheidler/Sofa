---
schema: 1
id: sofa-obyog44ymxppydsg
title: Reject tracked symlinks before reading repository text into quality prompts
type: chore
created: '2026-12-23T10:56:27Z'
author: sofa
source: null
external_ref: sofa:quality-review:428292006ce54f5b513e3b51058e3a06
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component quality · function level
Location: src/sofa/quality.py:list_repo_files/_chunk_files/_read_text
Observed: A tracked symlink such as `src/example.py -> /home/user/.ssh/id_rsa` or `-> /etc/passwd` is indistinguishable from a normal blob after `--name-only` enumeration and can be read as repository source.
Expected: Only regular files whose resolved real path is inside the scanned repository are read; symlink entries (git mode 120000) and other non-regular entries are skipped or rejected.
Evidence: `list_repo_files` runs `git ls-tree -r --name-only -z HEAD` and returns only path names, discarding file modes; downstream `_chunk_files` calls `_read_text(repo, path)` for those names. The observed read path only detects binary content via `b"\0" in raw[:4096]` and has no visible `is_symlink`/`resolve()` containment check.
Suggested change: Use `git ls-tree -r -z --long` or `--format` to capture file modes and skip mode `120000`, and additionally verify with `lstat()`/`realpath()` that each path is a regular file contained under `Path(repo).resolve()` before opening it.
Impact: high · Effort: s · Confidence: medium
Check/sensor: Add a test in tests/sofa/test_quality.py under ComponentDiscoveryTests that commits a symlink to an outside temporary file, records model prompts during `scan_project`, and asserts the outside content never appears; run `python -m unittest tests.sofa.test_quality.ComponentDiscoveryTests`.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The quality scanner enumerates repository paths and then reads their contents for smell and review prompts. A repository can contain a tracked symlink pointing outside the checkout, so following such paths can expose host files to the model and to generated reports or issues. The scan should read only regular files whose resolved paths remain inside the repository.
Finding key: quality-tracked-symlink-read
