---
schema: 1
id: sofa-kex57foyodv2gfov
title: None further; restated addressed
type: chore
created: '2026-12-16T06:10:29Z'
author: sofa
source: null
external_ref: sofa:review-finding:31840217eb128e4c5b46428e2a28f46e49785aeb999392dcc672bd0d31c8cf8a
links:
- type: discovered-from
  target: sofa-115d64400a5dd9e97c7e6251ea638b3c
- type: duplicates
  target: sofa-ibgsaoq54sw4lcdb
attachments: []
---

Independently found by the review of sofa-115d64400a5dd9e97c7e6251ea638b3c (pull request #116) and filed rather than fixed there.

severity: major
attribution: pre-existing-unrelated
location: src/sofa/promote.py finish_rejected_reset and its merge re-entry call site
scenario: Crash between resolve_conflict persisting the reject record and its git reset; the task re-enters the merge step with the worktree still at the rejected head.
expected: Per the original demand: a unittest pinning the split window — reset --hard completed on re-entry when HEAD equals rejected_head, and a companion case where HEAD has moved and no reset runs — executed green in the full suite.
observed: What changed: the demanded pin now exists and executes. run_reset drives finish_rejected_reset with a fake git recorder: HEAD==rejected_head issues ['reset','--hard','THEIRS0'] and logs implement.merge_conflict_reset_resumed; a missing theirs resets to origin/main; HEAD=='REWORK1' issues no reset; a record without outcome=='rejected' is a no-op; a Refused reset logs implement.merge_conflict_reset_failed and stays quiet on the resume log; the merge re-entry test pins the ordering reset before integrate_main.
evidence: Head inventory contains all six tests.sofa.test_promote.FinishRejectedResetTests cases; suite 1190/1190 green at head 0b3ba115; implementer response 31840217 names the class; the diff adds it in tests/sofa/test_promote.py.
suggested fix: None further; restated addressed.
