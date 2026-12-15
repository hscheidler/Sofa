---
schema: 1
id: sofa-56ee64fdcecdb99b9a4c48170a24fa47
title: 'Acceptance: C3'
type: chore
created: '2026-12-15T02:23:27Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-56ee64fdcecdb99b9a4c48170a24fa47
links: []
attachments: []
---

{"artifact":"tests/sofa/test_research.py","check":"Assert argv[0] == '/sentinel/sandbox' (the sandbox_command(source) result) and argv[1] == '/usr/bin/prlimit'.","expected":"Seam pinned: prefix still comes from sandbox_command(source), nothing injected between prefix and prlimit. Source: argv = [*sandbox_command(source), ...] src/sofa/research.py:305.","id":"C3","kind":"executable"}
