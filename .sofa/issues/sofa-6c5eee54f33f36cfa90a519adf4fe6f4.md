---
schema: 1
id: sofa-6c5eee54f33f36cfa90a519adf4fe6f4
title: 'Acceptance: c5-cumulative-diff-retained'
type: chore
created: '2026-12-15T09:36:03Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-6c5eee54f33f36cfa90a519adf4fe6f4
links: []
attachments: []
---

{"artifact":"src/sofa/delivery.py:527","check":"Regression assertion: review context for every round still contains context['diff'] from base to current head, context['previous'] history slice, and context['previous_findings'] keyed as before.","expected":"Existing keys and cumulative diff semantics unchanged; adding delta removes nothing.","id":"c5-cumulative-diff-retained","kind":"executable"}
