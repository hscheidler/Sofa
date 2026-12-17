---
schema: 1
id: sofa-hme7ue4gvpc2f2ju
title: 'File a separate work item: wire Worker.push_and_open through the new…'
type: chore
created: '2026-12-16T08:12:51Z'
author: sofa
source: null
external_ref: sofa:review-finding:c1b36878c5387b59c5b86691349e41dfbed465c4c3c3d5e5b86432395dcba999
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
location: src/sofa/implement.py Worker.push_and_open (its own branch push still issued with a bare --force-with-lease); untouched by the 8c9be06..677ef00 diff
scenario: An implement/task flow publishes its branch through Worker.push_and_open from a fresh task worktree that has no remote-tracking ref for the branch - the same condition the new publish_branch docstring documents for task worktrees.
expected: Publishing asks the remote which commit it holds and leases exactly that sha (the behavior this change gives push_branch), so the push is accepted over a stale local view and refused if the branch moves between the two calls; a branch the remote does not have yet pushes without an expect clause.
observed: push_and_open still pushes with a bare --force-with-lease and no expect clause, so in a fresh worktree the push refuses with 'cannot force-with-lease without a remote-tracking ref' - the same failure mode this change fixes for Promoter.push_branch. This is pre-existing code the change did not cause or touch, so it is filed as its own work item and does not hold this pull request.
evidence: The verify step's retrospective at head 677ef00 reports: 'push_and_open in implement.py still pushes bare --force-with-lease for its own branch push. Same defect class, untouched by diff, pre-existing.' I could not read the push_and_open body directly (only the diff was supplied, and it contains no push_and_open hunk), so this rests on that report plus the diff's silence.
suggested fix: File a separate work item: wire Worker.push_and_open through the new Worker.publish_branch helper (ls-remote the held sha, push --force-with-lease=<ref>:<held>, no expect when absent) and add a guard case pinning the explicit expect clause, mirroring C2/C4/C5 from tests/sofa/test_promote_publish_divergence_guard.py.
