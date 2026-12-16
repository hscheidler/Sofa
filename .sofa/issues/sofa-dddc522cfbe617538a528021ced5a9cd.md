---
schema: 1
id: sofa-dddc522cfbe617538a528021ced5a9cd
title: Add deadline-prong green cases to ManualGateTests
type: task
created: '2026-12-16T03:49:41Z'
author: sofa
source: null
external_ref: sofa:task:sofa-dddc522cfbe617538a528021ced5a9cd
links:
- type: parent-child
  target: sofa-3lc5k7n7j7gcvo3s
- type: validates
  target: sofa-30e666db5575a1a08e7d7de3e3c3102d
- type: validates
  target: sofa-37f7a7dd4364e9982d2b350fd62b7028
- type: validates
  target: sofa-3e55dd8fbde0cd61d22cd8d4d4211b0e
- type: validates
  target: sofa-91d76ed1283d9b3943a2fcd11c69c2b5
attachments: []
---

Add two cases to ManualGateTests in tests/sofa/test_decisions.py. First: test_decide_refuses_a_non_owner_before_the_deadline_and_changes_nothing. Open a gate via open_decision (owner 'operator', gate_seconds=0) on a waiter carrying sofa:step-pending, persist with sofa:waiting. Capture deadline. Call decide(store, w, gate_id, 'approved', 'not-owner', 'go', now=deadline-1s); expect Refused naming 'only the named owner may decide before expiry' (src/sofa/decisions.py:73). Assert state still 'waiting', gate still open, labels unchanged (no sofa:q-*, no extra sofa:waiting). Second leg in the same case: decide(store, w, gate_id, 'approved', 'operator', 'go', now=deadline+1s) returns state 'expired', actor 'sofa-deadline', answer 'Decision deadline elapsed' (src/sofa/decisions.py:69-71). This leg is what makes the overdue mutant drive the case red (criterion C2). Second case: test_tick_expires_a_waiting_gate_at_its_deadline. Same fixture; tick(store, deadline+1s) returns exactly one result with state 'expired', notification.recipient == owner, second tick at deadline+2s returns empty, mirroring tests/sofa/planning_conformance.py:177-182 which discover never collects. Before writing, confirm C0: tests/sofa/test_inbox.py absent, no 'def answer' in src/sofa/decisions.py. Invariants: src/sofa/decisions.py unchanged; the 5 pre-existing cases untouched and green.
