---
schema: 1
id: sofa-owfetryv5ezy3rbc
title: 'Harden the shared trusted-record idiom: compute entry_sha256 from the stored…'
type: chore
created: '2026-12-13T06:55:53Z'
author: sofa
source: null
external_ref: sofa:review-finding:c7b935c05d6d041d1b462173f21722dc5171061cf19baeac2374d70adc839295
links:
- type: discovered-from
  target: sofa-9e1533199827172e33184f0feedfc2ce
- type: blocks
  target: sofa-kn3z4w32if6q5omz
attachments: []
---

Independently found by the review of sofa-9e1533199827172e33184f0feedfc2ce (pull request #68) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/alarm.py create path (store.create ~:115, stored-body read-back and corrective store.update ~:120-125); root idiom pre-existing on main at src/sofa/project.py:68-76 (file_issue)
scenario: The process crashes or is killed after store.create persists the alarm issue but before the corrective store.update re-digests the stored body (or before the alarm.raised event is emitted).
expected: A persisted trusted alarm record always carries metadata.sofa.source.entry_sha256 == sha256(stored description) so intake/classify accept it, and an interrupted creation is detectable and healable.
observed: In the interrupted state the record is persisted with the digest of the pre-normalization text; the dedupe path only bumps occurrences, last_seen, channels and silenced_until and never re-checks or re-corrects metadata.sofa.source, so the mismatch persists until a manual metadata repair. The post-create event emission has the same non-atomic ordering (event lost on crash between the writes).
evidence: Diff read: the correction runs on every create (alarm.py:122-125) and the dedupe path (:88-105) never touches sofa.source; guard C2's wrong_change records that intake/classify refuse a record whose entry_sha256 does not match the stored body; the two-write correction and post-create emission are mirrored verbatim from the pre-existing trusted writer src/sofa/project.py:68-76 on main, so the idiom's window is not caused by this change.
suggested fix: Harden the shared trusted-record idiom: compute entry_sha256 from the stored body within the create write itself, or make the dedupe path re-verify and re-correct metadata.sofa.source on match, or document the manual repair step; apply to src/sofa/project.py:68-76 and src/sofa/alarm.py together.
