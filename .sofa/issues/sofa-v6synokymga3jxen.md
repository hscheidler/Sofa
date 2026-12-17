---
schema: 1
id: sofa-v6synokymga3jxen
title: Read decide and tick bodies to confirm write order and the expiry data source,…
type: chore
created: '2026-12-14T14:21:41Z'
author: sofa
source: null
external_ref: sofa:review-finding:782b605706cb2bdc4694280e675321f74c3d466eb9aa088a3ef6bc5a4389ae10
links:
- type: discovered-from
  target: sofa-73faea7ea9fb2a7a1c8f299f61d834f1
- type: blocks
  target: sofa-6i5kth7kxe6e3pes
attachments: []
---

Independently found by the review of sofa-73faea7ea9fb2a7a1c8f299f61d834f1 (pull request #142) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/decisions.py:62-104 (decide, body not supplied); the same two-phase write shape is replicated by this change at decisions.py:107-136 (supersede_decision/_supersede_decision, explicit order at :129-135: persist waiter, persist gate, resolve_gate)
scenario: The process crashes (SIGKILL, power loss) after decide persists the waiter with its recorded decision but before it resolves the gate; the decision record is terminal while the native gate is still open, so any consumer waiting on the gate stays blocked until the deadline tick expires it.
expected: Either the waiter record and the gate resolution land in one crash-atomic write, or a repair path re-derives gate state from the terminal decision and closes it promptly, instead of resolution being left to deadline expiry (POLICY gate_seconds=3600).
observed: Two per-item persists with no cross-item transaction; after a mid-sequence crash the gate stays open up to the gate window and the recorded decision says terminal. Recovery that does exist is good: the state guard (:124-125) makes a retry close or second decide pass a no-op, and expiry tick eventually closes the gate, so the residue is delayed resolution, not corruption or a stuck workflow.
evidence: Static reasoning from code in evidence: persist(store, item, remove=...) writes one item per call (diff usage and tests/sofa/test_decision_unwind.py), and decide must both record the decision on the waiter and resolve the gate, so at least two persistent mutations exist and cannot be crash-atomic across items. decide's exact write order was not read (file not supplied); the order is explicit and confirmed for the replicated shape in this diff at decisions.py:129-135. This change follows the established decide pattern rather than widening its reach, so the window class is pre-existing; the replication is noted here and is not itself charged to this pull request.
suggested fix: Read decide and tick bodies to confirm write order and the expiry data source, then either add an atomic two-item write (or a startup repair sweep that closes gates whose recorded decisions are terminal) or pin the accepted crash residue and its expiry-tick self-heal in a test. Decide after the read, not from this static derivation; if the residue is accepted, the check to record is the code read plus an optional SIGKILL mid-sequence reproduction.
