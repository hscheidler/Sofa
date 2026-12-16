---
schema: 1
id: sofa-o2y4uouxbawkekz5
title: Wrap the per-item repair so a KeyError/ValueError (or decide refusal) for a…
type: chore
created: '2026-12-16T15:03:39Z'
author: sofa
source: null
external_ref: sofa:review-finding:eb464d0a2eda572a27e7ce8f26243fc026bd5b8c2818d4bed39cce194a021f29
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
location: src/sofa/decisions.py tick loop (present at base eeb6eee6332c0cd75dbc92d6787dee06108ee572; the head loop retains the same direct accesses outside the newly guarded shapes)
scenario: A sofa:waiting item whose decision block is a dict missing 'id' or 'state', or whose deadline is not an ISO datetime, is scanned during the refill tick.
expected: Following the defensive standard this change itself sets for a non-dict decision block, one damaged item should be skipped (or have its stale label dropped) so the remaining waiters are still repaired in the same sweep.
observed: Direct indexing d['id'] and d['state'] and datetime.fromisoformat(d['deadline']) raise, propagating out of tick and aborting the whole waiter sweep; because refill calls tick every cycle, a persistently damaged record keeps the boot repair from completing for any waiter.
evidence: Base tick body recovered from the diff's removed lines (d = item['metadata']['sofa']['decision']; d['state']; d['id']; datetime.fromisoformat(d['deadline'])) and the head loop show no try/except around the per-item repair; the new isinstance guard covers only a non-dict decision block, and no test exercises a dict-shaped damaged record.
suggested fix: Wrap the per-item repair so a KeyError/ValueError (or decide refusal) for a single damaged record is logged and skipped instead of aborting the whole waiter sweep and the refill cycle; the not-a-dict branch in this change is the pattern to extend.
