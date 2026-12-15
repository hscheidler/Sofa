---
schema: 1
id: sofa-307a7cd213ca04e9147cfdfa1e4f6ec5
title: 'Acceptance: C2'
type: chore
created: '2026-12-15T02:23:27Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-307a7cd213ca04e9147cfdfa1e4f6ec5
links: []
attachments: []
---

{"artifact":"tests/sofa/test_research.py","check":"Same recorder, command 'echo hi; wc -l src/sofa/research.py'. Assert argv[-4:] == ['--','/bin/sh','-c', command] and argv.count(command)==1.","expected":"sh -c wrapper pinned; command reaches shell as one verbatim element, never split. Fails if /bin/sh,-c or the -- separator is dropped. Source: src/sofa/research.py:306.","id":"C2","kind":"executable"}
