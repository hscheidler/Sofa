---
schema: 1
id: sofa-9d1f68eabbab6e7f2dc42ed78071a7f0
title: 'Acceptance: C2'
type: chore
created: '2026-12-13T23:05:42Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-9d1f68eabbab6e7f2dc42ed78071a7f0
links: []
attachments: []
---

{"artifact":"tests/sofa/test_runner.py","check":"python -m unittest tests.sofa.test_runner.TestPlanning.test_planning_steps_follow_the_declared_order","expected":"project_planner.steps emits planning keys in `scheduling.planning_order` order (mock profile with declared list `[p.plan-tasks, p.dedupe, p.intake]` yields that dict order); a key emitted but not declared raises ValueError at load. Absent before change -> new test, currently red.","id":"C2","kind":"executable"}
