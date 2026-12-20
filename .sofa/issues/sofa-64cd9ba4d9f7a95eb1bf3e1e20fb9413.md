---
schema: 1
id: sofa-64cd9ba4d9f7a95eb1bf3e1e20fb9413
title: Make symlink-refusal worktree test platform-independent or skip explicitly
type: task
created: '2026-12-20T05:42:46Z'
author: sofa
source: null
external_ref: sofa:task:sofa-64cd9ba4d9f7a95eb1bf3e1e20fb9413
links:
- type: parent-child
  target: sofa-yvns7sapbpjzy435
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component runner · component level
Location: tests/sofa/test_runner.py:WorktreeTests.test_symlinked_source_file_is_refused
Observed: The test is environment-dependent and can fail CI on platforms/filesystems without symlink checkout support.
Expected: The test directly creates the symlink fixture it needs or uses `unittest.skipUnless`/`skip` when symlinks or git mode-120000 support are unavailable.
Evidence: The test comment states it 'assumes a POSIX-like platform where git checks a mode-120000 entry out as a real symlink; elsewhere the refusal is unreachable, so the test errors loudly instead of passing silently.'
Suggested change: Guard with capability detection and skip; or create the symlink directly after checkout so the refusal path is always reachable.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Run `python -m unittest tests.sofa.test_runner.WorktreeTests.test_symlinked_source_file_is_refused` on a non-symlink platform; it should skip, not error.
Affected paths: tests/sofa/test_runner.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

test_symlinked_source_file_is_refused assumes git checks out a mode-120000 entry as a real symlink; elsewhere the refusal path is unreachable and the test errors instead of skipping.
Finding key: runner-symlink-test-flaky

Pinned intake evidence: {"expected":"The test directly creates the symlink fixture it needs or uses `unittest.skipUnless`/`skip` when symlinks or git mode-120000 support are unavailable.","location":"tests/sofa/test_runner.py:WorktreeTests.test_symlinked_source_file_is_refused","observed":"The test is environment-dependent and can fail CI on platforms/filesystems without symlink checkout support.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"test_symlinked_source_file_is_refused assumes git checks out a mode-120000 entry as a real symlink; elsewhere the refusal path is unreachable and the test errors instead of skipping.","sensor":"Run `python -m unittest tests.sofa.test_runner.WorktreeTests.test_symlinked_source_file_is_refused` on a non-symlink platform; it should skip, not error."}
