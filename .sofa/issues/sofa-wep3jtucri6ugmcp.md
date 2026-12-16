---
schema: 1
id: sofa-wep3jtucri6ugmcp
title: Read push_and_open to confirm the failure mode, then route it through…
type: chore
created: '2026-12-15T15:41:09Z'
author: sofa
source: null
external_ref: sofa:review-finding:22108cfdb71a2451e0101d681ae7c2473cf60fbf0aa7e960bfc72e9f5c90cc98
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
location: src/sofa/implement.py push_and_open (exact lines not in the supplied diff; reported by the verify handover)
scenario: A worktree-opening or other publication push made by push_and_open in a task worktree where no remote-tracking ref exists for the target branch (the same condition Worker.publish_branch's docstring documents), or where a fetch in the same flow refreshes the tracking ref before the push.
expected: Every publication push in Worker binds its lease to the sha the remote actually holds, as Worker.publish_branch now specifies, so a concurrent remote move refuses loudly instead of being judged against absent or refreshed tracking-ref knowledge.
observed: push_and_open reportedly still passes a bare --force-with-lease with no expect clause, leaving it on the tracking-ref contract this change's docstring documents as unreliable in the task worktree.
evidence: Verify handover statement naming push_and_open in src/sofa/implement.py with a bare --force-with-lease; its body is not in the supplied diff, so the failure mode (refusal vs unprotected overwrite) is not yet confirmed in code.
suggested fix: Read push_and_open to confirm the failure mode, then route it through Worker.publish_branch or give its push an explicit --force-with-lease=<ref>:<sha> expect from ls-remote; file as its own work item - it must not hold this pull request.
