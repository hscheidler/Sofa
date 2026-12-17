---
schema: 1
id: sofa-d9c03d0f2c1059bab12ffbbf1b2c1a68
title: 'Acceptance: C1'
type: chore
created: '2026-12-15T12:51:12Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-d9c03d0f2c1059bab12ffbbf1b2c1a68
links: []
attachments: []
---

{"artifact":"tests/sofa/test_storage_closed_at_write_boundary.py","check":"PYTHONPATH=src python -m unittest tests.sofa.test_storage_closed_at_write_boundary -v in task worktree; source: reproduction.test_ref","expected":"test_update_must_not_persist_unparseable_closed_at passes; round-tripped closed_at parses as aware UTC","id":"C1","kind":"executable"}
