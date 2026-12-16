---
schema: 1
id: sofa-04a4adac3ea6b2354eedad19cff2c7c6
title: 'Acceptance: c6-planning-contract'
type: chore
created: '2026-12-16T20:30:38Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-04a4adac3ea6b2354eedad19cff2c7c6
links: []
attachments: []
---

{"artifact":"src/sofa/planning.py CONTRACTS/PLANNING_PROCESSES; tests/sofa/test_planning.py","check":"Red test: PLANNING_PROCESSES lacks self-improvement (planning.py:19-20); checked_output for step scan-retrospectives raises 'not a planning step'. After change: contract exists and output validated.","expected":"self-improvement in PLANNING_PROCESSES; scan-retrospectives and compare-actual-to-estimate have CONTRACTS; project() handles them","id":"c6-planning-contract","kind":"executable"}
