---
schema: 1
id: sofa-fb790a3a0aa1cf31e1ab1b31aff214b3
title: 'Acceptance: C2-rework-filters-unchanged'
type: chore
created: '2026-12-14T08:27:46Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-fb790a3a0aa1cf31e1ab1b31aff214b3
links: []
attachments: []
---

{"artifact":"src/sofa/implement.py:752, src/sofa/implement.py:1010","check":"git -C /source diff -U0 src/sofa/implement.py | grep -E '^[-+].*(proof\\\"?\\\"? in \\(.fail., .weak.)|proof_failures)'","expected":"no output: both filters still enumerate only fail/weak, so proof='skipped' cannot trigger a protect-tests correction","id":"C2-rework-filters-unchanged","kind":"executable"}
