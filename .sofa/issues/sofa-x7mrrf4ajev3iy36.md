---
schema: 1
id: sofa-x7mrrf4ajev3iy36
title: 'Recorded check: read push_and_open in src/sofa/implement.py and confirm the…'
type: chore
created: '2026-12-15T15:40:52Z'
author: sofa
source: null
external_ref: sofa:review-finding:fa11e780d76df2562651be5e351774e4e168ac1f75bc6d2f1efa4704c90b68c4
links:
- type: discovered-from
  target: sofa-6f542f2d0113e4974ec34de5585da7b0
- type: duplicates
  target: sofa-numu4qby5k3t5yvi
attachments: []
---

Independently found by the review of sofa-6f542f2d0113e4974ec34de5585da7b0 (pull request #228) and filed rather than fixed there.

severity: major
attribution: pre-existing-unrelated
location: src/sofa/implement.py, push_and_open (reported by the verify handover; body not among this review's supplied sources)
scenario: Two writers touch the PR branch: this worktree holds a remote-tracking ref for the branch that is stale relative to the remote's true head, and another writer moves the remote head before this push lands.
expected: The publish is authorised against the sha the remote actually holds (explicit --force-with-lease=refs/heads/<branch>:<sha>), so a concurrent move refuses loudly; a worktree with no tracking ref fails loudly rather than silently.
observed: A bare --force-with-lease trusts the remote-tracking ref: where it is stale it authorises overwriting the moved head silently; where it is absent git refuses the push with a misleading lease diagnostic. These are exactly the failure modes this change's own publish_branch docstring documents as the reason the helper exists.
evidence: Verify-done handover for task sofa-6f542f2d0113e4974ec34de5585da7b0 states push_and_open still uses a bare --force-with-lease; the code was not visible to this step, so the call site itself is unread.
suggested fix: Recorded check: read push_and_open in src/sofa/implement.py and confirm the push argv lacks an explicit expect. Then route its branch publish through Worker.publish_branch (or add an explicit --force-with-lease=refs/heads/<branch>:<ls-remote-sha> expect) so a concurrent remote move refuses loudly. File as its own work item; it must not hold this pull request.
