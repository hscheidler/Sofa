---
schema: 1
id: sofa-1cc26eccb3475a3e83e4c9dfc19b8bcf
title: CLI JSON criterion and full build
type: task
created: '2026-12-15T07:26:03Z'
author: sofa
source: null
external_ref: sofa:task:sofa-1cc26eccb3475a3e83e4c9dfc19b8bcf
links:
- type: parent-child
  target: sofa-edf7zkyz3e3l2dsz
- type: validates
  target: sofa-7f9e7bc922a3831238bed8e904931ebb
- type: validates
  target: sofa-aa2fe69d154c4b9ae88642b518139688
- type: blocks
  target: sofa-bea73f6d55bc3ddfb9ff2feaad6ba67f
attachments: []
---

End-to-end CLI test in tests/sofa/test_stalled_dependents.py: tmp git repo fixture, `python -m sofa.project report <repo> --json`, exit 0, JSON contains stalled entry naming dependent and parked prerequisite. Then run check-build: ruff check ., mypy src/sofa src/ottoman src/diwan, PYTHONPATH=src unittest discover; all exit-zero, no new diagnostic.
