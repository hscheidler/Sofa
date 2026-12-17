---
schema: 1
id: sofa-y7vann6swcbyphg5
title: 'File a work item: add one case to the decide/answer suite asserting a second…'
type: chore
created: '2026-12-15T07:37:55Z'
author: sofa
source: null
external_ref: sofa:review-finding:88aa4cae86f0d0305bb31058d445560613da016b35600dd128267cdb108a1740
links:
- type: discovered-from
  target: sofa-ef18a0fb01660909b7d97c903fa1aa70
attachments: []
---

Independently found by the review of sofa-ef18a0fb01660909b7d97c903fa1aa70 (pull request #182) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/decisions.py:132 (answer pre-check) and src/sofa/decisions.py:51-100 (decide, unchanged)
scenario: Owner submits the inbox answer twice on the same gate while the deadline is still in the future (double click or retry): the second call passes answer's pre-check because decision state is 'approved', not 'waiting', and reaches decide unchanged. Whether decide refuses a decision on a non-waiting item is not pinned by any test in this change.
expected: A second answer on an already-decided gate is refused with no state change (history stays length 1), or the behavior is pinned by a test whichever way decide rules.
observed: Not observed as a failure: answer's pre-check deliberately lets state != 'waiting' through to decide, and neither C2 nor C3 nor any supplied evidence shows decide's response. The baseline suite (862 green, including the decide tests) may already pin this; the diff does not contain decide's body, so the concern stays a hypothesis about unchanged code.
evidence: tests/sofa/test_inbox.py:130 pre-check `d["state"] != "waiting" or now < datetime.fromisoformat(d["deadline"])` passes non-waiting states through; diff shows decide byte-unchanged; no supplied case exercises a second answer on a decided gate.
suggested fix: File a work item: add one case to the decide/answer suite asserting a second answer (or direct decide) on a gate whose decision is already recorded is refused with no state change, or read decide's body and record that the guard exists; do not hold this pull request on it - decide is unchanged and the pinned criteria are met.
