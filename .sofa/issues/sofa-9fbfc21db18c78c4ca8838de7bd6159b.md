---
schema: 1
id: sofa-9fbfc21db18c78c4ca8838de7bd6159b
title: Add typed ledger corruption contract
type: task
created: '2026-12-24T23:51:25Z'
author: sofa
source: null
external_ref: sofa:task:sofa-9fbfc21db18c78c4ca8838de7bd6159b
links:
- type: parent-child
  target: sofa-ook3rydx3kxtfjdd
attachments: []
---

Add CorruptLedger beside Refused.
Base sqlite3.DatabaseError.
Add storage_error and header probe.
Wrap Ledger.__init__, report, report readers.
Keep message path-only.
Preserve tableless and OperationalError behavior.
