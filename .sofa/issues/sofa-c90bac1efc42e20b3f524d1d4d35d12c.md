---
schema: 1
id: sofa-c90bac1efc42e20b3f524d1d4d35d12c
title: Pin ctx case, guard mutant, full-suite proof
type: task
created: '2026-12-16T04:07:59Z'
author: sofa
source: null
external_ref: sofa:task:sofa-c90bac1efc42e20b3f524d1d4d35d12c
links:
- type: parent-child
  target: sofa-75wh2z2upnf6yjbh
- type: blocks
  target: sofa-b56b034b8406f4bb6704c3911569febf
attachments: []
---

Add the ctx-bound case and no-keyword pin shape to tests/sofa/test_citation_gate.py so at least one call binds on pin and one on ctx without tree= (C2); keep C0/C1 assertions intact. Declare the guard mutant that deletes the bound_tree loop (or damages the snapshot read) in impl.guards with case pointing at the pin-bound test, so prove_guards (src/sofa/implement.py:813) shows it red. Run tests/sofa/test_planning.py to prove every existing checked_output call site stays green and explicit tree wins (C4), then ruff, mypy and the full unfiltered suite (C6): 1203/1203, no new diagnostic.
