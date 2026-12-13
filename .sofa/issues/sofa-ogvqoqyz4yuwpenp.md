---
schema: 1
id: sofa-ogvqoqyz4yuwpenp
title: 'File separately: extract the consequence-text builder shared by decide and
  the…'
type: chore
created: '2026-12-13T10:08:52Z'
author: sofa
source: null
external_ref: sofa:review-finding:4b007b31b2992b0b12cea9c46e44a80115724bc2802acb101580722b28d373ec
links:
- type: discovered-from
  target: sofa-816c15874475b100d1353aea97bbd6db
- type: duplicates
  target: sofa-nk2gmhtqflw5ee2l
attachments: []
---

Independently found by the review of sofa-816c15874475b100d1353aea97bbd6db (pull request #64) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/decisions.py new _inbox_choices (additive insertion :103-228, approx :138-141); counterpart decide consequence construction at src/sofa/decisions.py:73-91 (body not supplied)
scenario: The consequence strings in decide are later edited without updating the inbox copy, and the two surfaces of the same policy diverge.
expected: One shared source for the approve/deny consequence text, or a parity test tying inbox choices to what decide produces.
observed: Still present in head: _inbox_choices re-encodes both strings inline; the new tests pin keys approved/denied and truthiness only. No implementer action this round — filed as its own work item last round.
evidence: Head diff read; no parity pin exists in tests/sofa/test_inbox.py; suite green (459/459).
suggested fix: File separately: extract the consequence-text builder shared by decide and the inbox, or add a parity test against decisions.py:73-91; as a first check, diff the two texts. Filed; must not hold this pull request.
