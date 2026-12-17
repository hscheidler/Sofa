---
schema: 1
id: sofa-n2n7pcohz24dxenf
title: Extend the defensive read so a waiting decision whose deadline is missing or…
type: chore
created: '2026-12-16T15:05:06Z'
author: sofa
source: null
external_ref: sofa:review-finding:6bcfb04254cb8dfe51b2191ee0e0d5a0b0bb9dc89b40f27b76a53240f44d7cf1
links:
- type: discovered-from
  target: sofa-ca3aeca83227b1655c6df5fdc20da9ae
attachments: []
---

Independently found by the review of sofa-ca3aeca83227b1655c6df5fdc20da9ae (pull request #275) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/decisions.py, tick deadline branch `datetime.fromisoformat(d["deadline"])` - identical direct read at base eeb6eee; this diff preserves it unchanged
scenario: A sofa:waiting item carries a decision block with state waiting whose deadline field is missing or unparseable; the next tick reaches the deadline branch and raises KeyError or ValueError, aborting the repair of every remaining waiter.
expected: One damaged record skips its own repair, as the new missing-decision-block case already does, and the remaining waiters in the sweep are still repaired.
observed: The defensive isinstance(d, dict) guard covers a missing block only; d["deadline"] is read directly inside datetime.fromisoformat, so the exception propagates and ends the sweep. Base tick had the identical exposure, so this change neither caused nor widened it.
evidence: Head hunk and base lines from the supplied diff: the base code read the same d["deadline"] subscript at the same branch position. Static read of both revisions; not executed.
suggested fix: Extend the defensive read so a waiting decision whose deadline is missing or unparseable skips its own repair instead of raising, keeping the boot-repair sweep alive for the other waiters. File as its own defect on pre-existing code; it must not hold this pull request.
