---
schema: 1
id: sofa-nic3vrh3h3vsqdku
title: 'File a standalone diagnostic item: add a positive expiry guard for…'
type: chore
created: '2026-12-16T15:04:01Z'
author: sofa
source: null
external_ref: sofa:review-finding:ac9824c2e932c44e841c5c20a673699271d5e238723c243b23e17dc8ab5094d2
links:
- type: discovered-from
  target: sofa-ca3aeca83227b1655c6df5fdc20da9ae
attachments: []
---

Independently found by the review of sofa-ca3aeca83227b1655c6df5fdc20da9ae (pull request #275) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/decisions.py tick deadline branch (unchanged context lines carried verbatim from base eeb6eee)
scenario: A waiting decision past its deadline must expire through decide with the sofa-deadline notification and close its gate — the one behavior base tick performed, which this change promises to preserve ('The deadline keeps its place ahead of the next_step repair').
expected: A positive guard: overdue waiting-labeled item, tick expires it with notification, gate closed, label dropped — failing if the deadline branch is deleted or reordered behind the next_step repair.
observed: All three new fixtures are non-overdue or closed, so none drives the deadline branch at head; base ManualGateTests had no tick case; the C7 guard mutation only makes the branch fire early and would not notice its deletion.
evidence: Deadline branch appears in the diff as unchanged context lines; runner inventory at 604a636c lists no expiry-driving tick case; supplied guard proofs cover the other branches only.
suggested fix: File a standalone diagnostic item: add a positive expiry guard for decisions.tick (overdue waiter expires with notification, gate closed, label dropped), mutation-guarded against deletion or demotion of the deadline branch.
