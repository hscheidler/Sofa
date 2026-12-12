---
schema: 1
key: component-delivery
created: '2026-12-12T07:38:34Z'
expires: null
status: active
source: []
links:
- architecture
- schema-diwan
supersedes: []
---

src/sofa/implement.py, delivery.py, promote.py - implementation and merge.

A task in ready-for-implementation runs on a worktree branch sofa/task-<id>: worktree -> related-tasks ->
protect-tests (the protected regression set) -> implement -> check-build; a validator then runs
adversarial-review -> merge. Unlike planning, delivery steps run commands (tests, build) in their worktree.
