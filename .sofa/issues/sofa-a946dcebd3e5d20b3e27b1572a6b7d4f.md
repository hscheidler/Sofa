---
schema: 1
id: sofa-a946dcebd3e5d20b3e27b1572a6b7d4f
title: 'Acceptance: c3-no-payload-timeout'
type: chore
created: '2026-12-14T17:19:53Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-a946dcebd3e5d20b3e27b1572a6b7d4f
links: []
attachments: []
---

{"artifact":"src/sofa/checks.py:75-76","check":"review diff: handler uses getattr/_partial tolerating TimeoutExpired with output=None and stderr=None; output then equals the old 'timed out' string","expected":"payload-less timeout produces the previous record (exit 124, reason present, passed False), no AttributeError/TypeError","id":"c3-no-payload-timeout","kind":"checklist"}
