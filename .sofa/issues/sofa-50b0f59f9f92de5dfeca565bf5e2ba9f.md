---
schema: 1
id: sofa-50b0f59f9f92de5dfeca565bf5e2ba9f
title: 'Acceptance: c1'
type: chore
created: '2026-12-16T17:23:52Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-50b0f59f9f92de5dfeca565bf5e2ba9f
links: []
attachments: []
---

{"artifact":"tests/sofa/test_decisions.py (new ManualGateTests case, proposed name test_tick_expires_an_overdue_waiter)","check":"PYTHONPATH=src python -m unittest tests.sofa.test_decisions.ManualGateTests.test_tick_expires_an_overdue_waiter -v","expected":"Case absent now (fails: no such test). After change: passes and asserts one tick past deadline returns the waiter with state=expired, actor=sofa-deadline, gate closed, sofa:waiting dropped, notification recipient==owner, sofa:notify present, and a second tick returns [].","id":"c1","kind":"executable"}
