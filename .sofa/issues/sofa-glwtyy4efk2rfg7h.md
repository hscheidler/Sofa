---
schema: 1
id: sofa-glwtyy4efk2rfg7h
title: Symlinked-source worktree test is platform-dependent and errors rather than
  skipping
type: chore
created: '2026-12-20T04:16:44Z'
author: sofa
source: null
external_ref: sofa:quality-review:4bad36d09cad76e71eb6a5deb9746ed3
links:
- type: duplicates
  target: sofa-yvns7sapbpjzy435
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component runner · component level
Location: tests/sofa/test_runner.py:WorktreeTests.test_symlinked_source_file_is_refused
Observed: Platform/environment-dependent test that fails rather than degrades when symlinks are unavailable.
Expected: The test skips with a clear reason (or uses a portable fixture) when symlink checkout is unsupported, so CI results reflect behavior, not host config.
Evidence: Test comment states it 'assumes a POSIX-like platform where git checks a mode-120000 entry out as a real symlink; elsewhere the refusal is unreachable, so the test errors loudly instead of passing silently.'
Impact: medium · Effort: s · Confidence: high
Check/sensor: Run the test with `core.symlinks=false` / on a non-POSIX runner and assert it reports skip, not error; `python -m unittest tests.sofa.test_runner.WorktreeTests` in both environments.
Affected paths: tests/sofa/test_runner.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`test_symlinked_source_file_is_refused` builds a symlink fixture and its own comment admits it assumes a POSIX-like platform where git checks out a mode-120000 entry as a real symlink, erroring elsewhere. On a filesystem or git config without symlink mode it cannot reach the refusal path, producing a spurious failure in CI.
Finding key: runner-symlink-test-flaky
