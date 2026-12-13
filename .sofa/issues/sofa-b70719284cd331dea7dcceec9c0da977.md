---
schema: 1
id: sofa-b70719284cd331dea7dcceec9c0da977
title: 'Acceptance: single-result'
type: chore
created: '2026-12-13T14:14:20Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-b70719284cd331dea7dcceec9c0da977
links: []
attachments: []
---

{"artifact":"tests/sofa/delivery_conformance.py","check":"In same case, query ledger: SELECT step, perspective, state, count(*) FROM runs WHERE item=? GROUP BY 1,2,3; read metadata.sofa.delivery.review","expected":"One 'done' ledger run per perspective; d['review'] written once with reports keyed by exactly d['perspectives'] and one verdict; second advance does not rewrite review","id":"single-result","kind":"executable"}
