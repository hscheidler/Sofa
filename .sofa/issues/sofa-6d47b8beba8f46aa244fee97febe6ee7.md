---
schema: 1
id: sofa-6d47b8beba8f46aa244fee97febe6ee7
title: 'Acceptance: C3'
type: chore
created: '2026-12-15T21:45:16Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-6d47b8beba8f46aa244fee97febe6ee7
links: []
attachments: []
---

{"artifact":"src/sofa/implement.py:662-669","check":"mock sofa.implement.subprocess.run; Worker.git('/repo','commit','-m','a\\0b')","expected":"Refused naming the NUL-bearing arg; run.assert_not_called()","id":"C3","kind":"executable"}
