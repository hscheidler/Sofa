---
schema: 1
id: sofa-4e6cd28d33164ba5ef87abc6f92eac51
title: 'Acceptance: C5'
type: chore
created: '2026-12-14T11:42:37Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-4e6cd28d33164ba5ef87abc6f92eac51
links: []
attachments: []
---

{"artifact":"tests/sofa/test_decisions.py","check":"PYTHONPATH=src python -m unittest tests.sofa.test_decisions.ManualGateTests.test_decide_answers_a_manual_gate_and_resumes_the_waiter","expected":"Still green: approved decision sets next_step=worktree, adds queue label, removes sofa:waiting, closes gate. Green at base (runner 755 pass).","id":"C5","kind":"executable"}
