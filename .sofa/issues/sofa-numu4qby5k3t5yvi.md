---
schema: 1
id: sofa-numu4qby5k3t5yvi
title: Route push_and_open's push through Worker.publish_branch (or give it the same…
type: chore
created: '2026-12-15T15:41:26Z'
author: sofa
source: null
external_ref: sofa:review-finding:941d23af4b3f770c789139be1582b7029bc8af39ffad958dabc0f929acfd5aa8
links:
- type: discovered-from
  target: sofa-6f542f2d0113e4974ec34de5585da7b0
- type: blocks
  target: sofa-7irav3fz5vbvy7le
attachments: []
---

Independently found by the review of sofa-6f542f2d0113e4974ec34de5585da7b0 (pull request #228) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/implement.py, push_and_open (call site not shown in supplied diff; line numbers unavailable)
scenario: Any task delivery that goes through push_and_open runs git push --force-with-lease with no expect clause from a worktree whose remote-tracking ref for the target branch was never created (or is stale), the same condition publish_branch's docstring documents for the task worktree.
expected: Every publication push binds its lease to the sha the remote actually holds (the contract this change establishes in Worker.publish_branch), or carries no lease when the remote branch is absent.
observed: Per the verify handover (verification.handover.next), push_and_open still uses bare --force-with-lease: where the remote-tracking ref is missing git refuses the publish outright (fail-closed liveness failure), and where it exists the lease is judged against a possibly stale tracking ref rather than the remote's true head.
evidence: verification.handover.next of this run names the call site and the bare lease; lease semantics reasoning from the docstring this change adds. The call site is outside the supplied diff, so not directly re-read here.
suggested fix: Route push_and_open's push through Worker.publish_branch (or give it the same explicit --force-with-lease=<ref>:<expect> taken from ls-remote); confirm the call site and its worktree's tracking-ref state first.
