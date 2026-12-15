---
schema: 1
id: sofa-zbnzckz7lkqg6d4r
title: 'File as its own work item, not part of this PR: read push_branch and…'
type: chore
created: '2026-12-14T09:14:49Z'
author: sofa
source: null
external_ref: sofa:review-finding:cadc03bcb5ac34b1e96155f9af4e2d993d78d196bef07231cad01b115781677f
links:
- type: discovered-from
  target: sofa-7e160c0f4121ad2eb3b1d7549c3c75f7
- type: blocks
  target: sofa-e33qfmvjtvoxtldo
attachments: []
---

Independently found by the review of sofa-7e160c0f4121ad2eb3b1d7549c3c75f7 (pull request #134) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/promote.py:478-491 (new reject branch) versus the pre-existing publication path push_branch / ensure_worktree (criterion cites promote.py:426-448; sources not supplied)
scenario: A task branch was pushed and a PR is open before the conflict loop runs. The resolver answers outcome='unresolvable'; the reject branch resets the local task branch to theirs-or-origin/main while the remote branch still holds the rejected head. The next implement round commits on the reset branch and publishes it, possibly as a non-fast-forward push against the stale remote branch.
expected: Publishing the reworked branch succeeds (force-with-lease, branch delete+recreate, or equivalent in push_branch/ensure_worktree), or publication fails closed into the documented failure policy without data loss; either way the rejected work stays recoverable via the recorded rejected_head until the task is reworked.
observed: The change resets only the local branch and intentionally pins 'nothing is pushed' (both new tests assert pushed==[] and no push command); the supplied evidence contains no push_branch or ensure_worktree source, so whether publication tolerates the diverged state is unconfirmed. Rejected commits survive on the remote branch, the reflog, and the recorded impl.merge_conflict.rejected_head SHA.
evidence: src/sofa/promote.py:478-491 (reset --hard theirs-or-origin/main; rejected_head recorded; send_to_rework); tests/sofa/test_promote.py:508-573 (pushed==[], no push in fake git log, reset target pinned, single store row); push_branch and ensure_worktree absent from the revision bundle.
suggested fix: File as its own work item, not part of this PR: read push_branch and ensure_worktree and confirm (or add) non-fast-forward tolerance - push --force-with-lease or delete+recreate the task branch - for a branch whose local ref the unresolvable-reject path reset behind its published remote; keep the recorded rejected_head as the recovery pointer until confirmed.
