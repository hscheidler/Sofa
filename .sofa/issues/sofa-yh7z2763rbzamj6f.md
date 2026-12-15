---
schema: 1
id: sofa-yh7z2763rbzamj6f
title: 'As its own work item, never part of this PR: reword c3 to ''one new case…'
type: chore
created: '2026-12-14T06:13:39Z'
author: sofa
source: null
external_ref: sofa:review-finding:b974433758ffaed3202c729ea7506f50bff2e416d344bd77a729c76913cb58e7
links:
- type: discovered-from
  target: sofa-fc225d065e1aeae275dc5a6dc10111a4
attachments: []
---

Independently found by the review of sofa-fc225d065e1aeae275dc5a6dc10111a4 (pull request #126) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: task sofa-fc225d065e1aeae275dc5a6dc10111a4 criterion c3 expected text ('existing 4 tests plus 2 new cases pass') and stale artifact refs tests/sofa/test_delivery.py:13,30,46,56
scenario: A later verification or re-verification re-executes c3 against head and compares the promised '2 new cases' to the actual suite delta.
expected: Criterion text matches the specified change (one new case, CorrectionBranches.test_park) and current line refs, so a mechanical recheck passes without manual reconciliation.
observed: Expected text promises 2 new cases; executed evidence shows delta 642->643, i.e. the one specified test_park. c3 was scored pass only on task-description ground truth, and the artifact line refs do not match the current file layout.
evidence: Supplied criteria c3 text; verification c3 evidence stating the caveat and the rejected option (fail on count wording); diff showing one appended class with a single test method.
suggested fix: As its own work item, never part of this PR: reword c3 to 'one new case (CorrectionBranches.test_park); delta +1 over base 642' and refresh the artifact line refs, so future re-verification cannot force a make-work round.
