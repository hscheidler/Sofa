---
schema: 1
id: sofa-413c0dbf6bda9dd90fce7de2f0b4b634
title: Pin live proof=skipped through composed path
type: task
created: '2026-12-15T11:50:25Z'
author: sofa
source: null
external_ref: sofa:task:sofa-413c0dbf6bda9dd90fce7de2f0b4b634
links:
- type: parent-child
  target: sofa-iv3hglajp7mxylfj
- type: validates
  target: sofa-824a8f34072a8f5f29ee0c98e00bf31f
- type: blocks
  target: sofa-09e6d31d27308b9bfbb5316139ce8c0a
attachments: []
---

Only after origin/sofa/task-ef4a9f6cab769159d5b60312130db2e0 exists and proves guards can yield proof='skipped'. Extend GuardProofsCompositionTests with one case where real prove_guards emits a live skipped record. Assert advance filter src/sofa/implement.py:1047-1048 schedules no protect-tests correction and promote context src/sofa/promote.py:131 carries the skipped entry. Verify with git rev-parse --verify --quiet origin/sofa/task-ef4a9f6cab769159d5b60312130db2e0 before starting. Do not edit production code. Afterward: full tests/sofa/test_implement.py suite green on branch revision.
