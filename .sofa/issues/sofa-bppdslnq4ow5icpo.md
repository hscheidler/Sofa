---
schema: 1
id: sofa-bppdslnq4ow5icpo
title: 'File a follow-up work item: rewire push_and_open through Worker.publish_branch…'
type: chore
created: '2026-12-15T15:40:18Z'
author: sofa
source: null
external_ref: sofa:review-finding:5ee8cb6c2366b6cb994ed57891323b3afbfe8cb04b3b080aa3d48e26fa7e451d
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
location: src/sofa/implement.py (Worker.push_and_open)
scenario: A worker uses the pre-existing push_and_open path (push plus PR open) from a task worktree that has no remote-tracking ref for the target branch, or where the tracking ref is behind the remote's true head.
expected: Every publication path from the task worktree binds its lease to the sha the remote actually holds (the contract this change establishes for push_branch); a bare lease that cannot resolve a remote-tracking ref must fail closed rather than trust a stale ref.
observed: push_and_open was not wired through the new helper and still passes a bare --force-with-lease without an expect clause; whether its worktree context ever hits the absent-tracking-ref refusal or a stale-tracking-ref wrong-head authorisation was not established from code in this review.
evidence: Verifier handover (verified.verdict for this head) states push_and_open in src/sofa/implement.py still uses bare --force-with-lease; I did not read that function's body myself, so source-trust is reported-only and evidence-strength is hypothesis. The mechanism is corroborated in-code by this change's own publish_branch docstring, which documents that a bare lease is judged against a remote-tracking ref the task worktree never created.
suggested fix: File a follow-up work item: rewire push_and_open through Worker.publish_branch (or give it the same explicit-lease treatment), with a guard case mirroring test_stale_lease_push_refused_raises_and_keeps_rejected_head. Not part of this pull request.
