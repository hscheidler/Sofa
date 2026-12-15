---
schema: 1
id: sofa-eb4lsa4hcst535vl
title: 'File a separate item (not PR rework): strengthen park_reason assertions to…'
type: chore
created: '2026-12-14T12:47:29Z'
author: sofa
source: null
external_ref: sofa:review-finding:626ac7eac85d8889d8f2126ad879d16476a500c79eb6e8208cf69911e085a951
links:
- type: discovered-from
  target: sofa-fc225d065e1aeae275dc5a6dc10111a4
attachments: []
---

Independently found by the review of sofa-fc225d065e1aeae275dc5a6dc10111a4 (pull request #126) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_delivery.py — CorrectionBranches.test_park park_reason assertion (appended at head, ~:192-223); same containment style in the pre-existing DeliveryCorrectionPolicy cap-2 case
scenario: A future edit to the park branch at src/sofa/delivery.py:353-358 drops the review failure reason from park_reason (e.g. park_reason=f'Correction limit {cap}: ') while keeping the prefix; every registered park assertion (startswith in test_park, 'Correction limit 2' containment in the cap-2 case) still passes and the loss of the rationale ships undetected.
expected: park_reason carries the full 'Correction limit <cap>: <reason>' string so a parked task records why the work failed, not just that the cap was hit.
observed: The new test_park asserts only m['park_reason'].startswith('Correction limit 0: '); guard evidence for c2 records the cap-2 case as 'Correction limit 2' in park_reason (containment). No supplied evidence pins the reason suffix, and no guard mutation targets the reason text alone (the c2 mutation flips parked→implement and is caught by next_step). The unpinned-suffix state already exists on main: this change follows the established weaker assertion style rather than causing it. Limitation: full bodies of DeliveryCorrectionPolicy are unread, so an unread assertion could pin it.
evidence: Diff line: self.assertTrue(m['park_reason'].startswith('Correction limit 0: ')). Guard record c2 evidence: "'Correction limit 2' in park_reason". Production format visible in c2 mutation record: f"Correction limit {d['cap']}: {reason}". No mutation proof exercises a reason-suffix change.
suggested fix: File a separate item (not PR rework): strengthen park_reason assertions to assertEqual against the full expected string — 'Correction limit 0: wrong' in CorrectionBranches.test_park and the full 'Correction limit 2: <reason>' in the cap-2 DeliveryCorrectionPolicy case — so the carried review-failure rationale is pinned.
