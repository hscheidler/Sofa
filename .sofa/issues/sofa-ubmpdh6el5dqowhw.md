---
schema: 1
id: sofa-ubmpdh6el5dqowhw
title: 'File an item: read push_and_open in src/sofa/implement.py, confirm whether
  it…'
type: chore
created: '2026-12-15T15:40:35Z'
author: sofa
source: null
external_ref: sofa:review-finding:4ae9507f7042bfd08b94d48fe26c12258dc98ad10d7d2c56060317f32fbe8215
links:
- type: discovered-from
  target: sofa-6f542f2d0113e4974ec34de5585da7b0
- type: duplicates
  target: sofa-numu4qby5k3t5yvi
attachments: []
---

Independently found by the review of sofa-6f542f2d0113e4974ec34de5585da7b0 (pull request #228) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: src/sofa/implement.py push_and_open (per verify handover; not in this diff — must be read to confirm)
scenario: The same task-worktree context this change documents for push_branch (ad-hoc open never created a remote-tracking ref, and where one exists it can sit behind the remote's true head) applies to push_and_open's bare --force-with-lease push.
expected: Every publication of a task branch under Worker carries an explicit lease bound to the sha ls-remote reports, or no lease when the remote branch is absent — the contract publish_branch now implements.
observed: The verify step's handover reports push_and_open still issues a bare --force-with-lease and flags it as pre-existing and outside this task's criteria; the supplied diff does not contain that call site, so this rests on the prior step's statement, not on code read here. It is not caused by this change and must not hold this pull request.
evidence: verify handover 'next' field names push_and_open with bare --force-with-lease; diff shows no modification to it; no test or source text supplied to confirm or refute.
suggested fix: File an item: read push_and_open in src/sofa/implement.py, confirm whether it publishes a task branch with a bare lease, and route it through Worker.publish_branch with a guard case in the same style as tests/sofa/test_promote_publish_divergence_guard.py if so.
