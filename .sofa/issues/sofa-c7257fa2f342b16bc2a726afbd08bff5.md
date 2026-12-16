---
schema: 1
id: sofa-c7257fa2f342b16bc2a726afbd08bff5
title: 'Acceptance: C5-tick-mutation'
type: chore
created: '2026-12-16T03:49:41Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-c7257fa2f342b16bc2a726afbd08bff5
links: []
attachments: []
---

{"artifact":"tests/sofa/test_decisions_deadline_mutation_guard.py::test_every_deadline_prong_fails_under_its_literal_mutation[tick-expiry-removed]","check":"same command as C2","expected":"green: mutant 'elif now >= datetime.fromisoformat(d[\"deadline\"]):' -> 'elif False:' (src/sofa/decisions.py:120) fails C4","id":"C5-tick-mutation","kind":"executable"}
