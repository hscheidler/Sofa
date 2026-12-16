---
schema: 1
id: sofa-bddc68dcf821df02ff28971ada88514b
title: 'Acceptance: C4'
type: chore
created: '2026-12-15T12:30:54Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-bddc68dcf821df02ff28971ada88514b
links: []
attachments: []
---

{"artifact":"src/sofa/planning.py:802 (`if question:` col 12), :803 open_decision col 16","check":"ast/grep: column of `if question:` and `open_decision(` inside `_project_dispatch`, and no `with writer` enclosing them","expected":"`if question:` at column <=8, call at <=12, writer scope outside helper argument-passing","id":"C4","kind":"executable"}
