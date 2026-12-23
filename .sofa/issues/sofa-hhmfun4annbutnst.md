---
schema: 1
id: sofa-hhmfun4annbutnst
title: Make snapshot revision match the files scanned in dirty worktrees
type: chore
created: '2026-12-23T10:43:27Z'
author: sofa
source: null
external_ref: sofa:quality-review:749f1e6adf80d2db13ff73e43770ed8d
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component quality · component level
Location: src/sofa/quality.py:revision_of, list_repo_files, _read_text
Observed: Snapshot provenance is inconsistent for dirty working trees; modified content is labelled HEAD and new files are invisible.
Expected: Either read file contents from the recorded revision (e.g., `git show <rev>:<path>`) or detect a dirty/untracked tree and record explicit working-tree provenance and include the corresponding files.
Evidence: `revision_of` runs `git rev-parse HEAD^{commit}` and returns the SHA; `list_repo_files` runs `git ls-tree -r --name-only -z HEAD`; `_read_text` reads raw bytes from the checkout path. Thus a modified tracked file is read with working-tree content while the snapshot revision remains HEAD, and an untracked file is never listed.
Suggested change: Choose one provenance model: read from the git object store at the recorded revision, or label the snapshot working-tree/dirty and include untracked non-ignored files consistently; fail or warn when the worktree is dirty.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Test: commit a file, modify it without committing, run `scan_project`, assert snapshot revision and scanned content agree; add an untracked file and assert documented include/exclude behavior.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Snapshots record revision_of(repo) as HEAD SHA and enumerate files from HEAD, but file contents are read from the working tree. On a dirty checkout, changed files are attributed to the wrong revision and untracked new files are omitted; consumers cannot use revision for audit/reproducibility.
Finding key: quality-snapshot-provenance-dirty-tree
