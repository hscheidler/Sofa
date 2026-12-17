---
schema: 1
id: sofa-9952e593edeadfadd4a26ad4dc7caea7
title: Comment abandon-before-store at both park call sites and document the pr_reconcile
  pop
type: task
created: '2026-12-17T12:11:09Z'
author: sofa
source: null
external_ref: sofa:task:sofa-9952e593edeadfadd4a26ad4dc7caea7
links:
- type: parent-child
  target: sofa-evsibaqo7ih5dkwn
attachments: []
---

Precondition: PR #313 merged first. Task starts on a tree that already contains `self.abandon_pull_request(task, m)` in both parked branches and `impl.pop("pr_reconcile", None)` ahead of the early returns. At HEAD 25894de those lines are absent: grep pr_reconcile src tests rc=1; no abandon call in src/sofa/implement.py:2365-2387 or src/sofa/promote.py:1363-1381. Do not add the pop or the abandon call here; that is PR #313's work. Change 1: add `# abandon before the store update: a park must not persist with the pull request still open` directly above `self.abandon_pull_request(task, m)` in Worker.project (src/sofa/implement.py parked branch) and in Promoter.project_validate (src/sofa/promote.py parked branch). Change 2: extend the Worker.abandon_pull_request docstring (src/sofa/implement.py:2188-2193) with one clause: 'Any stale impl.pr_reconcile marker is dropped here, unconditionally and before the early returns, so even an already-abandoned park clears it.' Keep the existing marker-after-success sentence. No behavior, signature, control-flow or test change. Protected: tests/sofa/test_promote.py AbandonIdempotencyTests may not be edited. After: both constraints readable at the lines where they can be broken; diff is comment plus docstring prose only.
