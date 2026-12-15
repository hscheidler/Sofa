---
schema: 1
id: sofa-xeypc4c3eykcpnta
title: 'Filed as its own work item, never part of this pull request: make the probe…'
type: chore
created: '2026-12-14T02:43:13Z'
author: sofa
source: null
external_ref: sofa:review-finding:a8e3d2f2e1dd358fb305877dd4546f4cc9d8ecee6d1ac0f7050c9532a735c07d
links:
- type: discovered-from
  target: sofa-115d64400a5dd9e97c7e6251ea638b3c
- type: duplicates
  target: sofa-pcuxytl6fn4kfsvo
attachments: []
---

Independently found by the review of sofa-115d64400a5dd9e97c7e6251ea638b3c (pull request #116) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/promote.py:249-253 (find_followup try/except Exception -> return None; unchanged context lines in this diff) feeding the create path at src/sofa/promote.py:268-286 (file_followup)
scenario: store.list() raises transiently (for example one unreadable or undecodable row) while an item with the same external_ref is already filed: find_followup swallows the error and returns None, file_followup reads None as 'not filed' and creates a second item with the same external_ref. The probe-then-create window is also unserialized, so concurrent filings of the same signature could both miss (caller concurrency not evidenced; noted as secondary).
expected: A probe that could not be completed must not be read as a negative: the read error surfaces, or the create is refused, so an already-filed follow-up cannot be duplicated by a failed probe.
observed: except Exception returns None on any list failure (context lines identical on both sides of the diff hunk); file_followup then proceeds to load_workflow and store.create. Pre-existing on base f09bf8b5; this change neither caused nor widened it — the added legacy ref does not alter the failure path.
evidence: Diff context lines at src/sofa/promote.py:249-253; file_followup early-return-then-create structure at :268-286; the tests' FollowupStore shows store.create is the only duplicate backstop, with no error path for a failed list.
suggested fix: Filed as its own work item, never part of this pull request: make the probe fail closed — find_followup propagates the list failure (or file_followup refuses to create when the probe did not complete) — and record the serialization assumption for probe-then-create.
