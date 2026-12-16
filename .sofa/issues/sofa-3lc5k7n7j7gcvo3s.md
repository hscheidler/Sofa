---
schema: 1
id: sofa-3lc5k7n7j7gcvo3s
title: File a follow-up task to add a mutation proof whose old/new pair removes the…
type: chore
created: '2026-12-16T01:08:16Z'
author: sofa
source: null
external_ref: sofa:review-finding:3086983ab645970b2d5d544ef753f12df7b6e3bdef4aab0fd933b069ecc6431f
links:
- type: discovered-from
  target: sofa-ef18a0fb01660909b7d97c903fa1aa70
- type: blocks
  target: sofa-iy65pellre4innjv
attachments: []
---

Independently found by the review of sofa-ef18a0fb01660909b7d97c903fa1aa70 (pull request #182) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_inbox.py::test_inbox_keeps_owner_and_expiry_rules deadline prong (gate_seconds=0 owner answer)
scenario: A future edit to answer's deadline pre-check (or decide's expiry comparison) could in principle weaken the late-offer refusal while the green case still passes, because no mutation proof exists that drives the case to failure through the deadline branch specifically.
expected: Every prong of a pinned refusal is backed by an executable mutation so a weakening edit fails a sensor.
observed: Not a defect at this head and not caused by it: the deadline prong IS executed by the green C3 case with no-state-change assertions, and the guard's own notes record why the mutation could not be written as literal old/new before the answer body existed; static reasoning (pre-check removed -> decide coerces to expired -> state change -> _unchanged fails) covers the sensor direction. Now that the answer body exists, a literal mutation is writable — filed as its own follow-up work item, not a condition of this pull request.
evidence: guards[C3].evidence ('not writable as literal old/new until that body exists') and verification.not_verified first entry; the case itself is green in 864/864.
suggested fix: File a follow-up task to add a mutation proof whose old/new pair removes the `need(d["state"] != "waiting" or now < datetime.fromisoformat(d["deadline"]), ...)` pre-check in answer() and asserts test_inbox_keeps_owner_and_expiry_rules fails; run it once with the next change that touches decisions.py.
