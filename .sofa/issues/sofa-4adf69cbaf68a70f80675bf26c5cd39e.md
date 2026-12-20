---
schema: 1
id: sofa-4adf69cbaf68a70f80675bf26c5cd39e
title: Expose criterion_staleness in verify-done context
type: task
created: '2026-12-17T12:59:05Z'
author: sofa
source: null
external_ref: sofa:task:sofa-4adf69cbaf68a70f80675bf26c5cd39e
links:
- type: parent-child
  target: sofa-c2rf5fxiqzfqv37k
- type: blocks
  target: sofa-9ff5924c5e206a7989b93f8959361a76
attachments: []
---

In src/sofa/implement.py call `staleness` on the worktree head and set `ctx["criterion_staleness"]` in the `protect-tests`/`verify-done` branch beside `ctx["sources"]`/`ctx["citation_gaps"]` (implement.py:1813-1815) and the checks branch (implement.py:1860-1862). Pass `impl["last_check"]["checks"]` counts and `impl.get("guards", [])`. On verify-done accept, persist `out["criterion_staleness"]` into `impl["verification"]` (implement.py:2275). Add ContextCase to tests/sofa/test_criterion_staleness.py: stale criterion -> notes nonempty, clean -> `[]`.
