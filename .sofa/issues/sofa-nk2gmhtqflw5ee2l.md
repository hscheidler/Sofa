---
schema: 1
id: sofa-nk2gmhtqflw5ee2l
title: 'Filed separately: extract the approve/deny consequence-text builder into one…'
type: chore
created: '2026-12-13T10:08:56Z'
author: sofa
source: null
external_ref: sofa:review-finding:7b11ccb9cd4dd8fe7e1ac8bee4a054b3dadd21d5ca3680078dde94b2169d421f
links:
- type: discovered-from
  target: sofa-816c15874475b100d1353aea97bbd6db
- type: blocks
  target: sofa-gf3sci5cwcv4mtzs
attachments: []
---

Independently found by the review of sofa-816c15874475b100d1353aea97bbd6db (pull request #64) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/decisions.py new _inbox_choices (additive insertion :103-228, approx :138-141); counterpart is the decide consequence construction at src/sofa/decisions.py:73-91 (body not supplied)
scenario: An operator reads the approved/denied choice text in an inbox row; later the consequence strings in decide are edited (queue label, failed-work queue, resume wording) without updating the inbox copy, and the two surfaces of the same policy diverge.
expected: Per the task spec ('choices approved/denied with the consequences decide produces, decisions.py:73-91'), the inbox choice descriptions stay identical to what decide actually does, enforced by one shared source or a pinning test.
observed: Unchanged in head: _inbox_choices still re-encodes the approve/deny consequence strings inline ('resume the {resume} step on sofa:q-{queue}' / 'park the waiter on sofa:q-failed-work with the owner's answer'); no shared helper with decide and no parity pin was added this round. Remains filed as its own work item; not part of this pull request.
evidence: Head diff read: the inline strings and the keys-only test pin (choices exactly approved/denied, truthy) are as previously recorded; decide's body was not supplied this round, so parity remains unverifiable here.
suggested fix: Filed separately: extract the approve/deny consequence-text builder into one helper used by both decide and the inbox, or add a parity test asserting each inbox row's choices equal the strings decide produces at decisions.py:73-91.
