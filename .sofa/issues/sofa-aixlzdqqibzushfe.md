---
schema: 1
id: sofa-aixlzdqqibzushfe
title: 'Separate work item: validate remind_at (and escalate_to non-blank) at…'
type: chore
created: '2026-12-16T14:55:21Z'
author: sofa
source: null
external_ref: sofa:review-finding:351e60bbdaf89bdd6b665c0a5ba6d3cc2fb0ec4c1b2d86750e1fe4ceb7a1565c
links:
- type: discovered-from
  target: sofa-8e6e8b76b64e31f5df494cad387b945b
- type: duplicates
  target: sofa-n2n7pcohz24dxenf
attachments: []
---

Independently found by the review of sofa-8e6e8b76b64e31f5df494cad387b945b (pull request #274) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/decisions.py:307-321 (_due) and 103-113 (tick loop order)
scenario: A future caller stores a malformed or naive remind_at (the field is persisted by open_decision without boundary validation); when it comes due, _due raises inside tick's loop, aborting the pass for every waiting item. The same shared-loop abort already existed at base for an unreadable or naive deadline.
expected: Per-stamp problems either fail at the write boundary (like owner does via text() in open_decision) or degrade to a skip with a recorded anomaly on the affected record, so one bad field cannot hold every waiter's expiry and reminder processing hostage. The change's stated intent — 'a gate whose reminder or deadline cannot be read must not sit past that deadline with nothing recorded' — does not require aborting the other waiters in the same pass.
observed: _due raises Refused on an unreadable or zone-less stamp, and tick calls it for remind_at and deadline inside the loop with no per-item containment; base had the same abort shape over the single internally-generated deadline. The change widens the surface to caller-supplied remind_at without adding a write-time check, so the latent poison-input set grows while the abort scope stays the whole loop.
evidence: src/sofa/decisions.py head: 'except (TypeError, ValueError): raise Refused("decision timestamp is unreadable")' and need(stamp.utcoffset() is not None, ...); the tick reminder branch calls _due(d["remind_at"], now) with the caller-supplied field; open_decision persists remind_at unvalidated; base tick hunk shows one unguarded fromisoformat over the deadline per pass. Head suite 1293/1293; ruff and mypy exit 0.
suggested fix: Separate work item: validate remind_at (and escalate_to non-blank) at open_decision time so a malformed or naive stamp is refused when the record is written, and/or isolate the per-item _due refusal so one unreadable stamp skips or parks only its own record instead of aborting the shared tick pass.
