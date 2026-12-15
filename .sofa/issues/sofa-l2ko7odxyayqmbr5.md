---
schema: 1
id: sofa-l2ko7odxyayqmbr5
title: Let store.list() failures propagate out of find_followup (or return a distinct…
type: chore
created: '2026-12-14T01:09:33Z'
author: sofa
source: null
external_ref: sofa:review-finding:b0129044772a325119ff5a9e78d876119f19d805fbd56cbca6b8f9a9a11ffefa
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
location: src/sofa/promote.py:248-251 (find_followup, try/except around self.store.list()); unchanged from base f09bf8b5
scenario: A re-review files a follow-up while the work-item store transiently fails list() (locked or partially readable ledger) but still accepts create(): find_followup returns None, file_followup treats it as 'nothing filed' and creates a second copy of an already-filed follow-up.
expected: A store read failure is distinguishable from a clean miss: it either propagates so file_followup aborts before creating, or the caller is told the probe was inconclusive; an already-filed follow-up is never filed twice.
observed: except Exception: return None makes an unreadable store indistinguishable from 'nothing filed', so the duplicate the follow-up guard exists to prevent can still be created when the store half-fails.
evidence: The try/except appears as unchanged context lines in the head hunk and is present at base f09bf8b5; consequence follows from reading file_followup's sole use of the None return. Not reproduced by execution (needs a store that fails list but succeeds create).
suggested fix: Let store.list() failures propagate out of find_followup (or return a distinct inconclusive sentinel) so file_followup aborts instead of creating a duplicate; keep returning None only for a clean miss.
