---
schema: 1
id: sofa-ibgsaoq54sw4lcdb
title: None further; restated addressed
type: chore
created: '2026-12-16T06:11:17Z'
author: sofa
source: null
external_ref: sofa:review-finding:557d0e0e056084068a9534af254d046cdcf5292bec4c5381c2efdcbfd5bdd46c
links:
- type: discovered-from
  target: sofa-115d64400a5dd9e97c7e6251ea638b3c
- type: blocks
  target: sofa-r3s32vw27koo3qmk
attachments: []
---

Independently found by the review of sofa-115d64400a5dd9e97c7e6251ea638b3c (pull request #116) and filed rather than fixed there.

severity: major
attribution: pre-existing-unrelated
location: src/sofa/promote.py finish_rejected_reset and its call site before integrate_main
scenario: Merge re-entry after the crash between the persisted reject record and its reset, with impl.merge_conflict outcome 'rejected' and HEAD at rejected_head.
expected: The new recovery path executed by a check before merge: reset issued on re-entry at the rejected head, negative guard cases, no source change needed.
observed: What changed: the surface this round previously reported as run by no check is now run by six executed cases, including the head-moved negative (no reset, nothing discarded), the refused-reset branch, and the merge re-entry ordering. The unexecuted-new-path condition no longer holds.
evidence: Head inventory contains all FinishRejectedResetTests cases; suite 1190/1190 green; implementer response 557d0e0e confirms five direct cases plus the ordering case; diff adds the class.
suggested fix: None further; restated addressed.
