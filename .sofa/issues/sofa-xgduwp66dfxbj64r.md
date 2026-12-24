---
schema: 1
id: sofa-xgduwp66dfxbj64r
title: Failed worktree verification leaves a poisoned worktree that blocks every retry
type: chore
created: '2026-12-20T04:20:25Z'
author: sofa
source: null
external_ref: sofa:quality-review:d9afebbcc80d7c6fb217f39a6adf9815
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component runner · component level
Location: src/sofa/runner.py:worktree
Observed: A failed verification leaves the tree on disk. Subsequent attempts skip creation because `tree.exists()` is true, so they re-run the same verification against the same bad tree and raise again.
Expected: Worktree provisioning should be idempotent and self-healing: a failed verification should remove or repair the private worktree (and prune the bare repo) so the next attempt recreates it from the pinned revision.
Evidence: `if not tree.exists(): git("--git-dir", ... "fetch" ...); git(... "worktree", "add" ...); git("-C", str(tree), "sparse-checkout" ...); git("-C", str(tree), "checkout" ...)` followed by `if (git("-C", str(tree), "rev-parse", "HEAD") != revision or ... or {p.name for p in tree.iterdir()} != expected or ...): raise Refused("unsafe or changed category-only worktree")`. No removal or repair occurs on the raise path.
Suggested change: On any verification failure, remove `tree`, run `git --git-dir repo worktree prune`, and retry creation once; or always recreate the worktree when HEAD/common-dir/contents do not match the pin.
Impact: high · Effort: m · Confidence: high
Check/sensor: Extend tests/sofa/test_runner.py WorktreeTests: pre-create `state/<name>` at the wrong HEAD (or with an extra file), call `worktree()` twice, and assert the second call either succeeds or the poisoned tree is removed.
Affected paths: src/sofa/runner.py, tests/sofa/test_runner.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`worktree()` creates the worktree only when `tree.exists()` is false, then verifies HEAD, common dir, status, contents and symlink state, raising `Refused` on any mismatch. If verification fails, the tree is left in place. The next dispatch for the same item sees it exists, skips fetch/worktree-add/checkout entirely, and fails verification again. A revision change, extra file, dirty status or symlink makes the item permanently undispatchable without manual cleanup.
Finding key: runner-worktree-poisoned-tree
