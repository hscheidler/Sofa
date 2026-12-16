---
schema: 1
id: sofa-whop2bvmzs6loc4e
title: 'File a work item: add a state-keyed sweep (for each *.state.json whose master…'
type: chore
created: '2026-12-15T11:36:19Z'
author: sofa
source: null
external_ref: sofa:review-finding:646e7d9b6651a95c6e11212d1b25e236f5931ec64b10073624edc056aaf13f35
links:
- type: discovered-from
  target: sofa-630f321bcf4be24ebc96f533fbcd3b5f
- type: blocks
  target: sofa-si6wshinh6552voi
attachments: []
---

Independently found by the review of sofa-630f321bcf4be24ebc96f533fbcd3b5f (pull request #195) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py reconcile() — main sweep keyed on self.issues.glob("*.md") (~466) and new history scan guard store.py:513-515; no state-keyed sweep anywhere in the supplied code
scenario: A master .md is removed by hand or externally while its .state.json survives and history still records the id with no deleted event; the operator runs Tracker.reconcile() to learn the store's health.
expected: Criterion C6 prose reads 'missing master or state file -> problem', and the component's foreign-writer philosophy says hand work is 'labelled for a person and every file stays where it is' — so the half pair should be named by the health sweep.
observed: Neither sweep names it: the master sweep never examines a masterless id, and the new history scan continues past any id whose state file is present ('or self._state_path(iid).is_file()') because _missing_pair's message ('missing master and state') assumes both files gone. Base a6bf5a8 behaves identically, so this change neither caused nor widened the silence, and no code path recreates a master from state or history, so the change's no-resurrection promise is unaffected.
evidence: Diff a6bf5a8..b0121d8: scan guard and _missing_pair message text confirmed in the diff; C6 test (tests/ottoman/test_store.py:409-456) covers state-removed and both-removed only — no master-removed case; guard evidence confirms state-removal reporting pre-exists via the main loop and is green at base. Static reasoning over an incomplete reconcile body: a state-keyed sweep elsewhere cannot be fully excluded from the supplied material.
suggested fix: File a work item: add a state-keyed sweep (for each *.state.json whose master is absent and whose id is in history: report 'missing master for {iid}', never recreate) with a master-removed guard test — or record a planner decision scoping C6 to state-missing + both-missing and tighten the criterion prose accordingly.
