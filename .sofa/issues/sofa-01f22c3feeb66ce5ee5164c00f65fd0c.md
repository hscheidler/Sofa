---
schema: 1
id: sofa-01f22c3feeb66ce5ee5164c00f65fd0c
title: 'Acceptance: c1-observable'
type: chore
created: '2026-12-15T13:08:09Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-01f22c3feeb66ce5ee5164c00f65fd0c
links: []
attachments: []
---

{"artifact":"sofa output (log line, metric or check)","check":"the system's own output (a log field, metric, error message or configured check) reports: Runner output does not distinguish 'suite passed with N modules skipped by the loader' from 'suite fully collected', so the promote-path gap was invisible until a human read the inventory.","expected":"the gap is closed: the next occurrence is reproducible from the system's output, without reporter-supplied evidence","id":"c1-observable","kind":"executable"}
