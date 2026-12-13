---
schema: 1
id: sofa-70dd190a1a6d1f9548d6f2ddf3cf7ded
title: 'Acceptance: c2'
type: chore
created: '2026-12-13T05:50:51Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-70dd190a1a6d1f9548d6f2ddf3cf7ded
links: []
attachments: []
---

{"artifact":"src/sofa/project_config.py:478-481 (mutation only, reverted)","check":"temporarily move `Ledger.create(db, 1, 1)` outside `if not db.exists():` (src/sofa/project_config.py:478-481), rerun c1, revert","expected":"c1 FAILS: pool resized on rerun; proves sensor guards the guard","id":"c2","kind":"executable"}
