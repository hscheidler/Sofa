---
schema: 1
id: sofa-3e55dd8fbde0cd61d22cd8d4d4211b0e
title: 'Acceptance: C4-tick-expiry-green'
type: chore
created: '2026-12-16T03:49:41Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-3e55dd8fbde0cd61d22cd8d4d4211b0e
links: []
attachments: []
---

{"artifact":"tests/sofa/test_decisions.py::ManualGateTests.test_tick_expires_a_waiting_gate_at_its_deadline","check":"PYTHONPATH=src python -m unittest tests.sofa.test_decisions.ManualGateTests.test_tick_expires_a_waiting_gate_at_its_deadline","expected":"green: one result state expired, notification.recipient == owner, second tick returns empty (matches tests/sofa/planning_conformance.py:177-182, uncollected)","id":"C4-tick-expiry-green","kind":"executable"}
