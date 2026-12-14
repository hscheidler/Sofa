---
schema: 1
id: sofa-3c201722d3dfdc0ecdfa67fec367340d
title: 'Acceptance: c1-timeout-grandchildren-dead'
type: chore
created: '2026-12-14T11:26:45Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-3c201722d3dfdc0ecdfa67fec367340d
links: []
attachments: []
---

{"artifact":"tests/sofa/test_check_timeout_grandchildren.py (reproduction sensor, recorded red: survivors [406904,406905])","check":"PYTHONPATH=src python -m unittest tests.sofa.test_check_timeout_grandchildren.CheckTimeoutGrandchildLeakTest.test_timeout_kills_forked_grandchildren","expected":"Test passes: no marker process survives in /proc after run() records exit 124 for a forking command at 1s timeout.","id":"c1-timeout-grandchildren-dead","kind":"executable"}
