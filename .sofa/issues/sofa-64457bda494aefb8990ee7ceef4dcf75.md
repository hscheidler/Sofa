---
schema: 1
id: sofa-64457bda494aefb8990ee7ceef4dcf75
title: 'Acceptance: c3-caller-reports-refused'
type: chore
created: '2026-12-15T06:33:58Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-64457bda494aefb8990ee7ceef4dcf75
links: []
attachments: []
---

{"artifact":"tests/sofa/test_planner.py","check":"Patch sofa.research.subprocess.run to raise TimeoutExpired; call project_planner.health(repo, research=True).","expected":"health surfaces Refused whose message names the probe, not raw exception text.","id":"c3-caller-reports-refused","kind":"executable"}
