---
schema: 1
id: sofa-3ec57cb5aa9b790659d7bceaf2c75d38
title: 'Acceptance: c5'
type: chore
created: '2026-12-15T19:20:15Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-3ec57cb5aa9b790659d7bceaf2c75d38
links: []
attachments: []
---

{"artifact":"src/sofa/project_config.py:159-160","check":"static read: fsync failure raises OSError out of write_json, finally tmp.unlink(missing_ok=True) removes temp, tmp.replace never runs on failure","expected":"OSError propagates to caller; target keeps previous bytes; no partial or zero-length target from a failed fsync","id":"c5","kind":"checklist"}
