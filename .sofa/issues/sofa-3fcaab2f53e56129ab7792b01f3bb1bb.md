---
schema: 1
id: sofa-3fcaab2f53e56129ab7792b01f3bb1bb
title: 'Acceptance: C3-owner-mutation'
type: chore
created: '2026-12-16T03:49:41Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-3fcaab2f53e56129ab7792b01f3bb1bb
links: []
attachments: []
---

{"artifact":"tests/sofa/test_decisions_deadline_mutation_guard.py::test_every_deadline_prong_fails_under_its_literal_mutation[owner-prong-removed]","check":"same command as C2","expected":"green: mutant 'need(action != \"expired\" and actor == d[\"owner\"], ...)' -> 'need(action != \"expired\", ...)' (src/sofa/decisions.py:73) fails C1","id":"C3-owner-mutation","kind":"executable"}
