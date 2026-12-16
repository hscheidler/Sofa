---
schema: 1
id: sofa-vtlvhjmjyc7rxiix
title: 'File as its own work item: read Worker.push_and_open at the filed revision;
  if…'
type: chore
created: '2026-12-16T08:11:51Z'
author: sofa
source: null
external_ref: sofa:review-finding:86abdf0bba1494efa7044542e2033e88c062139585013a89504345b4aa409196
links:
- type: discovered-from
  target: sofa-6f542f2d0113e4974ec34de5585da7b0
- type: duplicates
  target: sofa-hme7ue4gvpc2f2ju
attachments: []
---

Independently found by the review of sofa-6f542f2d0113e4974ec34de5585da7b0 (pull request #228) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: src/sofa/implement.py Worker.push_and_open (at head 677ef00; the function is outside this diff and was not read in source by this review)
scenario: A task publish that goes through push_and_open runs from a fresh task worktree with no remote-tracking ref for its branch, and the push is attempted with a bare --force-with-lease.
expected: The publish leases the commit the remote actually holds (as Worker.publish_branch now does) or refuses with a clear named reason instead of a bare lease that cannot resolve.
observed: Per the supplied verification record at head 677ef00, push_and_open still pushes a bare --force-with-lease for its own branch push — the same fresh-worktree refusal class this change fixes in Promoter.push_branch. Reported-only: the body was not supplied, so this review could not confirm it in code. Not caused by this change and not part of this pull request.
evidence: Verification record retrospective note at head 677ef00: push_and_open in implement.py still pushes bare --force-with-lease for its own branch push, same defect class, untouched by diff, pre-existing.
suggested fix: File as its own work item: read Worker.push_and_open at the filed revision; if it pushes a bare --force-with-lease, route it through Worker.publish_branch (or an explicit lease) and pin the argv with a guard case in that task.
