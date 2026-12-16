---
schema: 1
id: sofa-db8d2ed7133ed7c2642af5fec8ac1bb5
title: 'Acceptance: C1-gate-link-one-call'
type: chore
created: '2026-12-15T10:36:47Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-db8d2ed7133ed7c2642af5fec8ac1bb5
links: []
attachments: []
---

{"artifact":"tests/sofa/test_research_issue_detail.py (new; absent at base)","check":"unittest: open real Store fixture with gate+links+two step_runs; call read_issue{id} through gateway dispatch","expected":"single response carries issue.status/labels/links, gates[] with decision.state, steps[] run/step/state","id":"C1-gate-link-one-call","kind":"executable"}
