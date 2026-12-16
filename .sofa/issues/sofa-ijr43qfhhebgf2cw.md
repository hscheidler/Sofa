---
schema: 1
id: sofa-ijr43qfhhebgf2cw
title: 'File as its own work item: contain per-item failures in tick (try/except around…'
type: chore
created: '2026-12-16T15:04:23Z'
author: sofa
source: null
external_ref: sofa:review-finding:eb9cdd34544bc8a2695603ac6b73c200f77c10264291e8a96bc80286cc6b958b
links:
- type: discovered-from
  target: sofa-ca3aeca83227b1655c6df5fdc20da9ae
- type: duplicates
  target: sofa-n2n7pcohz24dxenf
attachments: []
---

Independently found by the review of sofa-ca3aeca83227b1655c6df5fdc20da9ae (pull request #275) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/decisions.py tick per-item body: replay reads d["id"] and the deadline branch parses datetime.fromisoformat(d["deadline"]) unguarded
scenario: A labeled waiter whose decision block is a dict but damaged - missing "id", missing "state", or a malformed deadline string - is reached inside the tick sweep; the first such item raises.
expected: Per the change's own stated rationale ("one damaged item skips its own repair instead of aborting every other waiter in this sweep"), the remaining waiters in the same sweep are still repaired.
observed: Only the not-a-dict shape is defended. A dict without "id" or "state", or with an unparsable deadline, still raises KeyError/ValueError and aborts every later waiter's repair until the record is fixed; base tick (removed lines of the diff) crashed identically on these shapes, so the residual abort is on main and not caused by this change, which strictly narrows it.
evidence: Diff eeb6eee..604a636c: defensive read covers only sofa.get("decision") not being a dict; d["id"] and d["deadline"] remain unguarded exactly as in base; no case in tests/sofa/test_decisions.py exercises a damaged dict record, so the suite stays green over this gap.
suggested fix: File as its own work item: contain per-item failures in tick (try/except around the per-item body, or extend the defensive read to validate the decision dict's required keys) so one malformed record cannot abort the remaining waiters' repair in the same tick.
